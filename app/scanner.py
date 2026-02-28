import os
import time
import logging
from typing import List, Tuple
from .database import DatabaseManager

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class FileScanner:
    def __init__(self, db_manager: DatabaseManager):
        """初始化文件扫描器"""
        self.db_manager = db_manager
        self.batch_size = 1000  # 批量处理大小
    
    def scan_directory(self, root_path: str = None) -> int:
        """
        扫描目录并建立索引
        返回扫描到的文件数量
        """
        if root_path is None:
            root_path = self.db_manager.root_path
        
        if not os.path.exists(root_path):
            logger.warning(f"扫描路径不存在: {root_path}")
            return 0
        
        logger.info(f"开始扫描目录: {root_path}")
        start_time = time.time()
        
        # 清空现有数据
        self.db_manager.clear_database()
        
        # 收集所有文件信息
        files_data = self._collect_files(root_path)
        
        # 批量插入到数据库
        total_files = len(files_data)
        inserted_count = 0
        
        for i in range(0, total_files, self.batch_size):
            batch = files_data[i:i + self.batch_size]
            self.db_manager.batch_insert_files(batch)
            inserted_count += len(batch)
            logger.info(f"已处理 {inserted_count}/{total_files} 个文件")
        
        end_time = time.time()
        duration = end_time - start_time
        
        logger.info(f"扫描完成! 总共 {total_files} 个文件，耗时 {duration:.2f} 秒")
        
        # 显示性能统计
        if total_files > 0:
            speed = total_files / duration
            logger.info(f"平均速度: {speed:.0f} 文件/秒")
            
            if total_files >= 50000:
                if duration < 3:
                    logger.info("✅ 满足 50k 文件 < 3 秒的性能要求")
                else:
                    logger.warning("⚠️ 未满足 50k 文件 < 3 秒的性能要求")
        
        return total_files
    
    def _collect_files(self, root_path: str) -> List[Tuple]:
        """
        收集目录中的所有文件信息
        返回 [(path, name, parent, size, mtime), ...] 列表
        """
        files_data = []
        
        try:
            # 使用 os.walk 递归遍历目录
            for dirpath, dirnames, filenames in os.walk(root_path):
                # 处理文件
                for filename in filenames:
                    file_path = os.path.join(dirpath, filename)
                    
                    try:
                        # 获取文件信息
                        stat_info = os.stat(file_path)
                        size = stat_info.st_size
                        mtime = int(stat_info.st_mtime)
                        
                        # 标准化路径分隔符
                        normalized_path = file_path.replace('\\', '/')
                        parent_dir = os.path.dirname(normalized_path).replace('\\', '/')
                        
                        files_data.append((
                            normalized_path,  # path
                            filename,         # name
                            parent_dir,       # parent
                            size,             # size
                            mtime             # mtime
                        ))
                        
                    except (OSError, IOError) as e:
                        logger.warning(f"无法访问文件 {file_path}: {e}")
                        continue
                
                # 可选：限制扫描深度或大小以提高性能
                # if len(files_data) > 100000:  # 限制最大文件数
                #     logger.warning("达到文件数量限制，停止扫描")
                #     break
                    
        except Exception as e:
            logger.error(f"扫描目录时出错 {root_path}: {e}")
        
        return files_data
    
    def incremental_scan(self, paths_to_scan: List[str]) -> int:
        """
        增量扫描指定路径列表
        用于处理新添加的目录或重新扫描某些区域
        """
        logger.info(f"开始增量扫描 {len(paths_to_scan)} 个路径")
        total_files = 0
        
        for path in paths_to_scan:
            if os.path.isfile(path):
                # 单个文件
                try:
                    stat_info = os.stat(path)
                    size = stat_info.st_size
                    mtime = int(stat_info.st_mtime)
                    parent_dir = os.path.dirname(path).replace('\\', '/')
                    filename = os.path.basename(path)
                    
                    self.db_manager.insert_file(
                        path.replace('\\', '/'), filename, parent_dir, size, mtime
                    )
                    total_files += 1
                    
                except (OSError, IOError) as e:
                    logger.warning(f"无法访问文件 {path}: {e}")
            else:
                # 目录，进行完整扫描
                file_count = self.scan_directory(path)
                total_files += file_count
        
        logger.info(f"增量扫描完成，新增 {total_files} 个文件")
        return total_files
    
    def verify_and_repair(self) -> dict:
        """
        验证数据库完整性并尝试修复
        返回验证结果统计
        """
        logger.info("开始数据库验证...")
        stats = {
            'total_db_files': 0,
            'existing_files': 0,
            'missing_files': 0,
            'orphaned_records': 0
        }
        
        try:
            # 获取数据库中所有文件路径
            conn = sqlite3.connect(self.db_manager.db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT path FROM files")
            db_paths = [row[0] for row in cursor.fetchall()]
            stats['total_db_files'] = len(db_paths)
            
            # 检查每个文件是否真实存在
            missing_files = []
            for path in db_paths:
                if not os.path.exists(path):
                    missing_files.append(path)
                    stats['missing_files'] += 1
                else:
                    stats['existing_files'] += 1
            
            # 删除不存在的文件记录
            if missing_files:
                logger.info(f"发现 {len(missing_files)} 个不存在的文件记录")
                for path in missing_files:
                    self.db_manager.delete_file(path)
                stats['orphaned_records'] = len(missing_files)
                logger.info("已清理孤立记录")
            
            conn.close()
            
        except Exception as e:
            logger.error(f"数据库验证失败: {e}")
        
        logger.info(f"验证完成: {stats}")
        return stats