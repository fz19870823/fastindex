import os
import time
import threading
import logging
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileSystemEvent
from typing import Callable
from .database import DatabaseManager

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class FileChangeHandler(FileSystemEventHandler):
    """文件系统变化处理器"""
    
    def __init__(self, db_manager: DatabaseManager, callback: Callable = None):
        self.db_manager = db_manager
        self.callback = callback
        self.change_queue = []  # 变化队列
        self.queue_lock = threading.Lock()
        
    def on_created(self, event: FileSystemEvent):
        """处理文件创建事件"""
        if not event.is_directory:
            logger.debug(f"文件创建: {event.src_path}")
            self._queue_change('created', event.src_path)
    
    def on_deleted(self, event: FileSystemEvent):
        """处理文件删除事件"""
        if not event.is_directory:
            logger.debug(f"文件删除: {event.src_path}")
            self._queue_change('deleted', event.src_path)
    
    def on_modified(self, event: FileSystemEvent):
        """处理文件修改事件"""
        if not event.is_directory:
            logger.debug(f"文件修改: {event.src_path}")
            self._queue_change('modified', event.src_path)
    
    def on_moved(self, event: FileSystemEvent):
        """处理文件移动/重命名事件"""
        if not event.is_directory:
            logger.debug(f"文件移动: {event.src_path} -> {event.dest_path}")
            # 移动操作需要删除旧记录并添加新记录
            self._queue_change('moved_from', event.src_path)
            self._queue_change('moved_to', event.dest_path)
    
    def _queue_change(self, action: str, path: str):
        """将变化加入队列"""
        with self.queue_lock:
            self.change_queue.append((action, path))
    
    def process_changes(self):
        """处理队列中的变化"""
        with self.queue_lock:
            if not self.change_queue:
                return
            
            changes = self.change_queue.copy()
            self.change_queue.clear()
        
        # 批量处理变化
        for action, path in changes:
            try:
                normalized_path = path.replace('\\', '/')
                
                if action == 'created':
                    self._handle_file_created(normalized_path)
                elif action == 'deleted':
                    self._handle_file_deleted(normalized_path)
                elif action == 'modified':
                    self._handle_file_modified(normalized_path)
                elif action == 'moved_from':
                    self._handle_file_deleted(normalized_path)
                elif action == 'moved_to':
                    self._handle_file_created(normalized_path)
                    
                # 调用回调函数（如果提供）
                if self.callback:
                    self.callback(action, normalized_path)
                    
            except Exception as e:
                logger.error(f"处理文件变化时出错 {action} {path}: {e}")
    
    def _handle_file_created(self, path: str):
        """处理文件创建"""
        try:
            if os.path.exists(path):
                stat_info = os.stat(path)
                size = stat_info.st_size
                mtime = int(stat_info.st_mtime)
                filename = os.path.basename(path)
                parent_dir = os.path.dirname(path)
                
                self.db_manager.insert_file(path, filename, parent_dir, size, mtime)
                logger.info(f"索引新增文件: {path}")
        except (OSError, IOError) as e:
            logger.warning(f"无法索引新文件 {path}: {e}")
    
    def _handle_file_deleted(self, path: str):
        """处理文件删除"""
        self.db_manager.delete_file(path)
        logger.info(f"移除索引文件: {path}")
    
    def _handle_file_modified(self, path: str):
        """处理文件修改"""
        try:
            if os.path.exists(path):
                stat_info = os.stat(path)
                size = stat_info.st_size
                mtime = int(stat_info.st_mtime)
                filename = os.path.basename(path)
                parent_dir = os.path.dirname(path)
                
                self.db_manager.update_file(path, filename, parent_dir, size, mtime)
                logger.debug(f"更新索引文件: {path}")
        except (OSError, IOError) as e:
            logger.warning(f"无法更新索引文件 {path}: {e}")


class FileWatcher:
    """文件监听器主类"""
    
    def __init__(self, db_manager: DatabaseManager, watch_path: str = None):
        self.db_manager = db_manager
        self.watch_path = watch_path or db_manager.root_path
        self.observer = None
        self.handler = None
        self.monitor_thread = None
        self.running = False
        self.process_interval = 1.0  # 处理间隔（秒）
        
    def start_watching(self, callback: Callable = None):
        """开始监听文件变化"""
        if not os.path.exists(self.watch_path):
            logger.warning(f"监听路径不存在: {self.watch_path}")
            return False
        
        try:
            logger.info(f"开始监听目录: {self.watch_path}")
            
            # 创建处理器
            self.handler = FileChangeHandler(self.db_manager, callback)
            
            # 创建观察者
            self.observer = Observer()
            self.observer.schedule(self.handler, self.watch_path, recursive=True)
            
            # 启动观察者
            self.observer.start()
            
            # 启动处理线程
            self.running = True
            self.monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
            self.monitor_thread.start()
            
            logger.info("文件监听器启动成功")
            return True
            
        except Exception as e:
            logger.error(f"启动文件监听器失败: {e}")
            return False
    
    def stop_watching(self):
        """停止监听"""
        logger.info("停止文件监听器...")
        self.running = False
        
        if self.observer:
            self.observer.stop()
            self.observer.join(timeout=5)
        
        if self.monitor_thread and self.monitor_thread.is_alive():
            self.monitor_thread.join(timeout=5)
        
        logger.info("文件监听器已停止")
    
    def _monitor_loop(self):
        """监控循环，定期处理变化队列"""
        while self.running:
            try:
                if self.handler:
                    self.handler.process_changes()
                time.sleep(self.process_interval)
            except Exception as e:
                logger.error(f"监控循环出错: {e}")
                time.sleep(1)  # 出错后短暂等待再继续
    
    def is_watching(self) -> bool:
        """检查是否正在监听"""
        return self.running and self.observer and self.observer.is_alive()
    
    def get_status(self) -> dict:
        """获取监听器状态"""
        return {
            'running': self.is_watching(),
            'watch_path': self.watch_path,
            'observer_alive': self.observer.is_alive() if self.observer else False,
            'thread_alive': self.monitor_thread.is_alive() if self.monitor_thread else False
        }


# 便捷函数
def create_watcher(db_manager: DatabaseManager, watch_path: str = None) -> FileWatcher:
    """创建文件监听器实例"""
    return FileWatcher(db_manager, watch_path)


def start_watcher_async(db_manager: DatabaseManager, watch_path: str = None, 
                       callback: Callable = None) -> FileWatcher:
    """异步启动文件监听器"""
    watcher = create_watcher(db_manager, watch_path)
    if watcher.start_watching(callback):
        return watcher
    return None