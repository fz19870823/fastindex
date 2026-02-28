import sqlite3
import os
import logging
from typing import List, Tuple, Optional
import yaml

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class DatabaseManager:
    def __init__(self, config_path: str = "config.yaml"):
        """初始化数据库管理器"""
        # 读取配置
        with open(config_path, 'r', encoding='utf-8') as f:
            self.config = yaml.safe_load(f)
        
        self.db_path = self.config['database_path']
        self.root_path = self.config['root_path']
        
        # 确保数据目录存在
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        
        # 初始化数据库
        self.init_database()
    
    def init_database(self):
        """初始化数据库和表结构"""
        logger.info("初始化数据库...")
        
        # 创建数据库连接
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        try:
            # 启用 WAL 模式
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            
            # 创建主表
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS files (
                    id INTEGER PRIMARY KEY,
                    path TEXT UNIQUE NOT NULL,
                    name TEXT NOT NULL,
                    parent TEXT NOT NULL,
                    size INTEGER,
                    mtime INTEGER
                )
            """)
            
            # 创建索引
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_name ON files(name)")
            cursor.execute("CREATE INDEX IF NOT EXISTS idx_parent ON files(parent)")
            
            # 创建 FTS5 虚拟表
            cursor.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS files_fts USING fts5(
                    name,
                    path,
                    content='files',
                    content_rowid='id'
                )
            """)
            
            # 创建触发器保持 FTS 同步
            cursor.executescript("""
                CREATE TRIGGER IF NOT EXISTS files_ai AFTER INSERT ON files BEGIN
                    INSERT INTO files_fts(rowid, name, path) VALUES (new.id, new.name, new.path);
                END;
                
                CREATE TRIGGER IF NOT EXISTS files_ad AFTER DELETE ON files BEGIN
                    INSERT INTO files_fts(files_fts, rowid, name, path) VALUES('delete', old.id, old.name, old.path);
                END;
                
                CREATE TRIGGER IF NOT EXISTS files_au AFTER UPDATE ON files BEGIN
                    INSERT INTO files_fts(files_fts, rowid, name, path) VALUES('delete', old.id, old.name, old.path);
                    INSERT INTO files_fts(rowid, name, path) VALUES (new.id, new.name, new.path);
                END;
            """)
            
            conn.commit()
            logger.info("数据库初始化完成")
            
        except Exception as e:
            logger.error(f"数据库初始化失败: {e}")
            raise
        finally:
            conn.close()
    
    def insert_file(self, path: str, name: str, parent: str, size: int, mtime: int):
        """插入单个文件记录"""
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO files (path, name, parent, size, mtime)
                VALUES (?, ?, ?, ?, ?)
            """, (path, name, parent, size, mtime))
            conn.commit()
        except Exception as e:
            logger.error(f"插入文件记录失败 {path}: {e}")
            conn.rollback()
        finally:
            conn.close()
    
    def batch_insert_files(self, files_data: List[Tuple]):
        """批量插入文件记录"""
        if not files_data:
            return
            
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.executemany("""
                INSERT OR REPLACE INTO files (path, name, parent, size, mtime)
                VALUES (?, ?, ?, ?, ?)
            """, files_data)
            conn.commit()
            logger.info(f"批量插入 {len(files_data)} 条记录")
        except Exception as e:
            logger.error(f"批量插入失败: {e}")
            conn.rollback()
        finally:
            conn.close()
    
    def delete_file(self, path: str):
        """删除文件记录"""
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM files WHERE path = ?", (path,))
            conn.commit()
        except Exception as e:
            logger.error(f"删除文件记录失败 {path}: {e}")
            conn.rollback()
        finally:
            conn.close()
    
    def update_file(self, path: str, name: str, parent: str, size: int, mtime: int):
        """更新文件记录"""
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute("""
                UPDATE files 
                SET name = ?, parent = ?, size = ?, mtime = ?
                WHERE path = ?
            """, (name, parent, size, mtime, path))
            conn.commit()
        except Exception as e:
            logger.error(f"更新文件记录失败 {path}: {e}")
            conn.rollback()
        finally:
            conn.close()
    
    def search_like(self, keyword: str, limit: int = 200) -> List[Tuple]:
        """LIKE 模式搜索"""
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT path, name, size, mtime 
                FROM files 
                WHERE LOWER(name) LIKE LOWER(?)
                ORDER BY name
                LIMIT ?
            """, (f"%{keyword}%", limit))
            return cursor.fetchall()
        finally:
            conn.close()
    
    def search_regex(self, keyword: str, limit: int = 200) -> List[Tuple]:
        """正则表达式搜索（先用 LIKE 粗筛）"""
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            # 先用 LIKE 粗筛提高性能
            pattern = ''.join(c for c in keyword if c.isalnum())
            if pattern:
                cursor.execute("""
                    SELECT path, name, size, mtime 
                    FROM files 
                    WHERE LOWER(name) LIKE LOWER(?)
                    ORDER BY name
                    LIMIT ?
                """, (f"%{pattern}%", limit * 2))  # 扩大搜索范围
            else:
                cursor.execute("""
                    SELECT path, name, size, mtime 
                    FROM files 
                    ORDER BY name
                    LIMIT ?
                """, (limit * 2,))
            
            results = []
            import re
            try:
                regex = re.compile(keyword, re.IGNORECASE)
                for row in cursor.fetchall():
                    if regex.search(row[1]):  # row[1] 是 name 字段
                        results.append(row)
                        if len(results) >= limit:
                            break
            except re.error as e:
                logger.error(f"正则表达式错误: {e}")
                return []
            
            return results
        finally:
            conn.close()
    
    def search_fts(self, keyword: str, limit: int = 200) -> List[Tuple]:
        """FTS5 全文搜索"""
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT f.path, f.name, f.size, f.mtime
                FROM files f
                JOIN files_fts ft ON f.id = ft.rowid
                WHERE ft MATCH ?
                ORDER BY rank
                LIMIT ?
            """, (keyword, limit))
            return cursor.fetchall()
        finally:
            conn.close()
    
    def get_tree(self, parent_path: str) -> Tuple[List[str], List[Tuple]]:
        """获取目录树结构"""
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            
            # 获取子目录
            cursor.execute("""
                SELECT DISTINCT parent 
                FROM files 
                WHERE parent LIKE ? AND parent != ?
                ORDER BY parent
            """, (f"{parent_path}%", parent_path))
            
            directories = [row[0] for row in cursor.fetchall() 
                          if row[0].count('/') == parent_path.count('/') + 1]
            
            # 获取该目录下的文件
            cursor.execute("""
                SELECT path, name, size, mtime
                FROM files 
                WHERE parent = ?
                ORDER BY name
            """, (parent_path,))
            
            files = cursor.fetchall()
            return directories, files
            
        finally:
            conn.close()
    
    def check_exists(self, keyword: str) -> Tuple[bool, int]:
        """检查文件是否存在"""
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT COUNT(*) 
                FROM files 
                WHERE LOWER(name) LIKE LOWER(?)
            """, (f"%{keyword}%",))
            
            count = cursor.fetchone()[0]
            return count > 0, count
        finally:
            conn.close()
    
    def get_file_count(self) -> int:
        """获取文件总数"""
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM files")
            return cursor.fetchone()[0]
        finally:
            conn.close()
    
    def clear_database(self):
        """清空数据库"""
        conn = sqlite3.connect(self.db_path)
        try:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM files")
            cursor.execute("DELETE FROM files_fts")
            conn.commit()
            logger.info("数据库已清空")
        except Exception as e:
            logger.error(f"清空数据库失败: {e}")
            conn.rollback()
        finally:
            conn.close()