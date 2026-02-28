from pydantic import BaseModel
from typing import List, Optional


class FileItem(BaseModel):
    """文件信息模型"""
    path: str
    name: str
    size: Optional[int] = None
    mtime: Optional[int] = None


class SearchResult(BaseModel):
    """搜索结果模型"""
    count: int
    exists: bool
    results: List[FileItem]


class TreeResult(BaseModel):
    """目录树结果模型"""
    directories: List[str]
    files: List[FileItem]


class ExistsResult(BaseModel):
    """存在性检查结果模型"""
    exists: bool
    count: int


class SearchRequest(BaseModel):
    """搜索请求模型"""
    keyword: str
    mode: str = "like"  # like / regex / fts
    limit: int = 200