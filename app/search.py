import logging
from typing import List, Tuple
from .database import DatabaseManager
from .models import FileItem, SearchResult, TreeResult, ExistsResult

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class FileSearcher:
    """文件搜索器"""
    
    def __init__(self, db_manager: DatabaseManager):
        self.db_manager = db_manager
        self.max_results = db_manager.config.get('max_results', 200)
    
    def search(self, keyword: str, mode: str = "like", limit: int = None) -> SearchResult:
        """
        执行文件搜索
        
        Args:
            keyword: 搜索关键词
            mode: 搜索模式 ("like", "regex", "fts")
            limit: 结果限制数量
            
        Returns:
            SearchResult: 搜索结果对象
        """
        if limit is None:
            limit = self.max_results
            
        logger.info(f"执行搜索: '{keyword}' 模式: {mode} 限制: {limit}")
        
        try:
            # 根据不同模式执行搜索
            if mode == "like":
                results = self.db_manager.search_like(keyword, limit)
            elif mode == "regex":
                results = self.db_manager.search_regex(keyword, limit)
            elif mode == "fts":
                results = self.db_manager.search_fts(keyword, limit)
            else:
                raise ValueError(f"不支持的搜索模式: {mode}")
            
            # 转换为 FileItem 对象
            file_items = [
                FileItem(
                    path=row[0],
                    name=row[1],
                    size=row[2],
                    mtime=row[3]
                ) for row in results
            ]
            
            # 检查是否存在匹配项
            exists = len(file_items) > 0
            
            logger.info(f"搜索完成: 找到 {len(file_items)} 个结果")
            
            return SearchResult(
                count=len(file_items),
                exists=exists,
                results=file_items
            )
            
        except Exception as e:
            logger.error(f"搜索执行失败: {e}")
            return SearchResult(count=0, exists=False, results=[])
    
    def get_tree(self, parent_path: str = "/") -> TreeResult:
        """
        获取目录树结构
        
        Args:
            parent_path: 父目录路径
            
        Returns:
            TreeResult: 目录树结果对象
        """
        logger.info(f"获取目录树: {parent_path}")
        
        try:
            directories, files_data = self.db_manager.get_tree(parent_path)
            
            # 转换文件数据为 FileItem 对象
            file_items = [
                FileItem(
                    path=row[0],
                    name=row[1],
                    size=row[2],
                    mtime=row[3]
                ) for row in files_data
            ]
            
            logger.info(f"目录树获取完成: {len(directories)} 个目录, {len(file_items)} 个文件")
            
            return TreeResult(
                directories=directories,
                files=file_items
            )
            
        except Exception as e:
            logger.error(f"获取目录树失败: {e}")
            return TreeResult(directories=[], files=[])
    
    def check_exists(self, keyword: str) -> ExistsResult:
        """
        检查文件是否存在
        
        Args:
            keyword: 搜索关键词
            
        Returns:
            ExistsResult: 存在性检查结果对象
        """
        logger.debug(f"检查文件存在性: {keyword}")
        
        try:
            exists, count = self.db_manager.check_exists(keyword)
            
            logger.debug(f"存在性检查结果: exists={exists}, count={count}")
            
            return ExistsResult(
                exists=exists,
                count=count
            )
            
        except Exception as e:
            logger.error(f"存在性检查失败: {e}")
            return ExistsResult(exists=False, count=0)
    
    def quick_search(self, keyword: str) -> List[FileItem]:
        """
        快速搜索（简化版本，主要用于API）
        
        Args:
            keyword: 搜索关键词
            
        Returns:
            List[FileItem]: 匹配的文件列表
        """
        result = self.search(keyword, mode="like", limit=50)
        return result.results
    
    def fuzzy_search(self, keyword: str, limit: int = 20) -> List[FileItem]:
        """
        模糊搜索（连续子串匹配）
        
        Args:
            keyword: 搜索关键词
            limit: 结果限制
            
        Returns:
            List[FileItem]: 匹配的文件列表
        """
        result = self.search(keyword, mode="like", limit=limit)
        return result.results
    
    def advanced_search(self, 
                       keyword: str, 
                       mode: str = "fts",
                       file_types: List[str] = None,
                       min_size: int = None,
                       max_size: int = None,
                       sort_by: str = "name") -> SearchResult:
        """
        高级搜索（预留扩展接口）
        
        Args:
            keyword: 搜索关键词
            mode: 搜索模式
            file_types: 文件类型过滤
            min_size: 最小文件大小
            max_size: 最大文件大小
            sort_by: 排序方式
            
        Returns:
            SearchResult: 搜索结果
        """
        # 当前实现基础搜索，后续可扩展高级功能
        return self.search(keyword, mode, self.max_results)
    
    def get_statistics(self) -> dict:
        """
        获取搜索统计信息
        
        Returns:
            dict: 统计信息字典
        """
        try:
            total_files = self.db_manager.get_file_count()
            
            # 可以添加更多统计信息
            stats = {
                'total_files': total_files,
                'max_results': self.max_results,
                'search_modes': ['like', 'regex', 'fts']
            }
            
            return stats
            
        except Exception as e:
            logger.error(f"获取统计信息失败: {e}")
            return {'error': str(e)}
    
    def validate_search_params(self, keyword: str, mode: str, limit: int) -> tuple:
        """
        验证搜索参数
        
        Returns:
            tuple: (is_valid, error_message)
        """
        # 验证关键词
        if not keyword or not keyword.strip():
            return False, "搜索关键词不能为空"
        
        # 验证模式
        supported_modes = ["like", "regex", "fts"]
        if mode not in supported_modes:
            return False, f"不支持的搜索模式: {mode}，支持的模式: {supported_modes}"
        
        # 验证限制数量
        if limit <= 0 or limit > 10000:
            return False, "结果限制必须在 1-10000 之间"
        
        return True, ""