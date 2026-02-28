import os
import sys
import logging
import asyncio
import uvicorn
from fastapi import FastAPI, Query, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from typing import Optional
import yaml

from .database import DatabaseManager
from .scanner import FileScanner
from .watcher import FileWatcher
from .search import FileSearcher
from .models import SearchRequest, SearchResult, TreeResult, ExistsResult

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 读取配置
CONFIG_PATH = "config.yaml"
if not os.path.exists(CONFIG_PATH):
    logger.error(f"配置文件不存在: {CONFIG_PATH}")
    sys.exit(1)

with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
    config = yaml.safe_load(f)

# 创建 FastAPI 应用
app = FastAPI(
    title="Linux 文件索引与搜索服务",
    description="类似 Everything 的文件索引与搜索系统",
    version="1.0.0"
)

# 全局变量
db_manager = None
file_scanner = None
file_watcher = None
file_searcher = None

def initialize_services():
    """初始化所有服务"""
    global db_manager, file_scanner, file_watcher, file_searcher
    
    try:
        logger.info("初始化服务...")
        
        # 初始化数据库管理器
        db_manager = DatabaseManager(CONFIG_PATH)
        
        # 初始化文件扫描器
        file_scanner = FileScanner(db_manager)
        
        # 初始化文件搜索器
        file_searcher = FileSearcher(db_manager)
        
        # 如果配置要求，执行首次扫描
        if config.get('scan_on_start', True) and db_manager.get_file_count() == 0:
            logger.info("执行首次全量扫描...")
            file_count = file_scanner.scan_directory()
            logger.info(f"首次扫描完成，索引了 {file_count} 个文件")
        
        # 如果配置要求，启动文件监听器
        if config.get('enable_watcher', True):
            file_watcher = FileWatcher(db_manager)
            if file_watcher.start_watching():
                logger.info("文件监听器启动成功")
            else:
                logger.warning("文件监听器启动失败")
        
        logger.info("所有服务初始化完成")
        
    except Exception as e:
        logger.error(f"服务初始化失败: {e}")
        raise

@app.on_event("startup")
async def startup_event():
    """应用启动事件"""
    initialize_services()

@app.on_event("shutdown")
async def shutdown_event():
    """应用关闭事件"""
    global file_watcher
    if file_watcher:
        file_watcher.stop_watching()
    logger.info("服务已关闭")

# API 路由

@app.get("/api/search", response_model=SearchResult)
async def search_files(
    keyword: str = Query(..., description="搜索关键词"),
    mode: str = Query("like", description="搜索模式: like / regex / fts"),
    limit: int = Query(200, description="结果限制数量")
):
    """
    搜索文件接口
    
    支持三种搜索模式：
    - like: 连续子串包含匹配
    - regex: 正则表达式搜索
    - fts: FTS5全文搜索
    """
    if not keyword.strip():
        raise HTTPException(status_code=400, detail="搜索关键词不能为空")
    
    # 验证搜索模式
    valid_modes = ["like", "regex", "fts"]
    if mode not in valid_modes:
        raise HTTPException(
            status_code=400, 
            detail=f"无效的搜索模式，支持: {valid_modes}"
        )
    
    try:
        result = file_searcher.search(keyword, mode, limit)
        return result
    except Exception as e:
        logger.error(f"搜索执行失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/tree", response_model=TreeResult)
async def get_directory_tree(
    parent: str = Query("/", description="父目录路径")
):
    """
    获取目录树结构
    
    返回指定目录下的子目录和文件列表
    """
    try:
        result = file_searcher.get_tree(parent)
        return result
    except Exception as e:
        logger.error(f"获取目录树失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/exists", response_model=ExistsResult)
async def check_file_exists(
    keyword: str = Query(..., description="搜索关键词")
):
    """
    检查文件是否存在
    
    返回是否存在匹配的文件及匹配数量
    """
    if not keyword.strip():
        raise HTTPException(status_code=400, detail="搜索关键词不能为空")
    
    try:
        result = file_searcher.check_exists(keyword)
        return result
    except Exception as e:
        logger.error(f"存在性检查失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/stats")
async def get_statistics():
    """
    获取系统统计信息
    """
    try:
        stats = file_searcher.get_statistics()
        return stats
    except Exception as e:
        logger.error(f"获取统计信息失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/status")
async def get_system_status():
    """
    获取系统状态信息
    """
    try:
        status = {
            "database": {
                "path": db_manager.db_path,
                "file_count": db_manager.get_file_count()
            },
            "watcher": file_watcher.get_status() if file_watcher else {"running": False},
            "config": {
                "root_path": config.get('root_path'),
                "scan_on_start": config.get('scan_on_start'),
                "enable_watcher": config.get('enable_watcher')
            }
        }
        return status
    except Exception as e:
        logger.error(f"获取系统状态失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/rescan")
async def trigger_rescan():
    """
    触发重新扫描
    """
    try:
        logger.info("开始重新扫描...")
        file_count = file_scanner.scan_directory()
        logger.info(f"重新扫描完成，索引了 {file_count} 个文件")
        return {"message": f"重新扫描完成，索引了 {file_count} 个文件"}
    except Exception as e:
        logger.error(f"重新扫描失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Web 界面路由
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/", response_class=HTMLResponse)
async def get_web_interface():
    """返回 Web 界面"""
    try:
        with open("static/index.html", "r", encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return """
        <!DOCTYPE html>
        <html>
        <head>
            <title>文件索引服务</title>
            <meta charset="utf-8">
        </head>
        <body>
            <h1>文件索引与搜索服务</h1>
            <p>服务已启动，请将 Web 界面文件放置在 static/index.html</p>
            <p><a href="/docs">API 文档</a></p>
        </body>
        </html>
        """

if __name__ == "__main__":
    # 直接运行时的配置
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )