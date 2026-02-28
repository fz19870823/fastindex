# Linux 文件索引与搜索服务

一个类似 Everything 的轻量级文件索引与搜索系统，专为 Linux 平台设计。

## 🎯 功能特性

- **快速搜索**：支持连续子串匹配、正则表达式、全文搜索三种模式
- **实时监听**：基于 inotify 的文件系统变化实时监听
- **高性能**：SQLite + FTS5 引擎，支持 100万+ 文件索引
- **Web 界面**：响应式 Web 界面，支持移动端访问
- **API 接口**：完整的 RESTful API
- **容器化部署**：Docker 支持，一键部署

## 🚀 快速开始

### Docker 部署（推荐）

```bash
# 构建镜像
docker build -t file-index-service .

# 运行容器（挂载实际目录）
docker run -d \
  --name file-index-service \
  -p 8000:8000 \
  -v /your/media/path:/data/media \
  -v file-index-data:/app/data \
  file-index-service
```

### 直接运行

```bash
# 安装依赖
pip install -r requirements.txt

# 启动服务
python -m app.main
```

## 📁 目录结构

```
file_index_service/
├── app/
│   ├── main.py          # FastAPI 主应用
│   ├── database.py      # 数据库管理
│   ├── scanner.py       # 文件扫描器
│   ├── watcher.py       # 文件监听器
│   ├── search.py        # 搜索逻辑
│   └── models.py        # 数据模型
├── static/
│   └── index.html       # Web 界面
├── data/
│   └── files.db         # SQLite 数据库
├── config.yaml          # 配置文件
├── requirements.txt     # Python 依赖
└── Dockerfile          # Docker 配置
```

## ⚙️ 配置说明

编辑 `config.yaml` 文件：

```yaml
# 要索引的根目录
root_path: "/data/media"

# 数据库文件路径
database_path: "./data/files.db"

# 启动时是否执行全量扫描
scan_on_start: true

# 是否启用文件监听
enable_watcher: true

# 搜索结果最大返回数量
max_results: 200
```

## 🌐 使用方法

### Web 界面

访问 `http://localhost:8000` 使用图形界面搜索。

### API 接口

#### 搜索文件
```bash
# 基本搜索
curl "http://localhost:8000/api/search?keyword=test&mode=like&limit=50"

# 正则搜索
curl "http://localhost:8000/api/search?keyword=.*\.txt$&mode=regex"

# 全文搜索
curl "http://localhost:8000/api/search?keyword=test document&mode=fts"
```

#### 获取目录树
```bash
curl "http://localhost:8000/api/tree?parent=/data/media"
```

#### 检查文件存在性
```bash
curl "http://localhost:8000/api/exists?keyword=readme"
```

#### 获取统计信息
```bash
curl "http://localhost:8000/api/stats"
```

#### 获取系统状态
```bash
curl "http://localhost:8000/api/status"
```

#### 重新扫描
```bash
curl -X POST "http://localhost:8000/api/rescan"
```

## 🔧 开发指南

### 本地开发

```bash
# 克隆项目
git clone <repository-url>
cd file_index_service

# 创建虚拟环境
python -m venv venv
source venv/bin/activate  # Linux/Mac
# 或 venv\Scripts\activate  # Windows

# 安装依赖
pip install -r requirements.txt

# 启动开发服务器
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### API 文档

启动服务后访问：
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## 📊 性能指标

| 文件数量 | 查询时间 | 扫描时间 |
|---------|---------|---------|
| 50K     | < 20ms  | < 3s    |
| 100K    | < 50ms  | < 5s    |
| 500K    | < 100ms | < 15s   |

## 🔒 安全说明

- 默认只监听本地 8000 端口
- 使用非 root 用户运行（Docker 环境）
- 支持基本的身份验证扩展
- 数据库存储在容器内或挂载卷中

## 🛠 故障排除

### 常见问题

1. **数据库锁定**
   ```bash
   # 检查数据库状态
   curl "http://localhost:8000/api/status"
   
   # 重启服务清除锁
   docker restart file-index-service
   ```

2. **文件监听失效**
   ```bash
   # 检查 inotify 限制
   cat /proc/sys/fs/inotify/max_user_watches
   
   # 增加限制（临时）
   echo 524288 | sudo tee /proc/sys/fs/inotify/max_user_watches
   ```

3. **搜索性能下降**
   ```bash
   # 重新扫描优化数据库
   curl -X POST "http://localhost:8000/api/rescan"
   ```

### 日志查看

```bash
# Docker 环境
docker logs file-index-service

# 直接运行
# 查看控制台输出
```

## 📈 监控与维护

### 系统监控

```bash
# 获取系统状态
curl "http://localhost:8000/api/status"

# 获取统计信息
curl "http://localhost:8000/api/stats"
```

### 定期维护

建议定期执行以下维护任务：

1. **数据库优化**：每周重新扫描一次
2. **日志清理**：定期清理旧日志文件
3. **备份策略**：定期备份数据库文件

## 🤝 贡献指南

欢迎提交 Issue 和 Pull Request！

### 开发规范

- 遵循 PEP 8 代码风格
- 编写单元测试
- 更新相关文档
- 使用有意义的提交信息

## 📄 许可证

MIT License

## 🆘 技术支持

如有问题，请提交 Issue 或联系维护者。