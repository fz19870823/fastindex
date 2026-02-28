# 📌 项目名称

**Linux 文件索引与搜索服务（类 Everything）**

---

# 🎯 一、项目目标

构建一个 Linux 平台下的文件索引与搜索系统，功能类似
**Everything**，但支持：

1. 首次全量扫描
2. 后续增量更新
3. 正则搜索
4. 连续子串包含匹配
5. Web API
6. 简易 Web 界面
7. 可扩展至 100万文件
8. 支持无人值守部署

---

# 🧱 二、技术栈（固定）

| 类型    | 技术                   |
| ----- | -------------------- |
| 语言    | Python 3.11+         |
| 数据库   | SQLite（启用 FTS5）      |
| Web框架 | FastAPI              |
| 文件监听  | watchdog（基于 inotify） |
| 前端    | 原生 HTML + JS         |
| 部署    | Docker               |

禁止使用：

* Elasticsearch
* MySQL
* 重型搜索引擎

保持轻量化。

---

# 🗂 三、目录结构（必须符合）

```text
file_index_service/
│
├── app/
│   ├── main.py          # FastAPI 入口
│   ├── database.py      # 数据库管理
│   ├── scanner.py       # 首次全量扫描
│   ├── watcher.py       # 增量监听
│   ├── models.py        # 数据结构
│   └── search.py        # 搜索逻辑
│
├── static/
│   └── index.html       # Web界面
│
├── data/
│   └── files.db
│
├── Dockerfile
└── requirements.txt
```

---

# 🗄 四、数据库设计

## 主表

```sql
CREATE TABLE files (
    id INTEGER PRIMARY KEY,
    path TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    parent TEXT NOT NULL,
    size INTEGER,
    mtime INTEGER
);
```

## 索引

```sql
CREATE INDEX idx_name ON files(name);
CREATE INDEX idx_parent ON files(parent);
```

## FTS5 虚拟表

```sql
CREATE VIRTUAL TABLE files_fts USING fts5(
    name,
    path,
    content='files',
    content_rowid='id'
);
```

要求：

* 使用 content 同步模式
* 插入/删除自动同步

---

# 🚀 五、功能要求

---

## 1️⃣ 首次启动行为

当数据库不存在时：

1. 自动创建数据库
2. 自动创建表结构
3. 自动执行全量扫描
4. 构建 FTS 索引
5. 输出日志

---

## 2️⃣ 全量扫描逻辑

* 遍历指定根目录（递归）
* 只索引文件，不索引目录
* 记录：

  * 文件完整路径
  * 文件名
  * 父目录
  * 文件大小
  * 修改时间
* 采用批量提交事务
* 性能要求：

  * 50k 文件 < 3 秒

---

## 3️⃣ 增量更新逻辑

使用 watchdog：

必须监听：

* 文件创建
* 文件删除
* 文件修改
* 文件重命名

规则：

| 事件       | 数据库操作           |
| -------- | --------------- |
| created  | INSERT          |
| deleted  | DELETE          |
| modified | UPDATE          |
| moved    | DELETE + INSERT |

要求：

* 线程安全
* 不阻塞主线程
* 不影响查询

---

## 4️⃣ 搜索功能要求

### A. 连续子串包含

SQL 逻辑：

```sql
WHERE lower(name) LIKE '%' || lower(?) || '%'
```

要求：

* 不拆词
* 连续匹配

---

### B. 正则搜索

规则：

1. 先用 LIKE 或 FTS 粗筛
2. 再用 Python re 二次过滤

支持：

* 忽略大小写
* 标准 Python 正则语法

---

### C. FTS 搜索

```sql
SELECT files.*
FROM files
JOIN files_fts ON files.id = files_fts.rowid
WHERE files_fts MATCH ?
```

用于：

* 多关键词
* 高性能查询

---

# 🌐 六、API 规范

---

## 1️⃣ 搜索接口

```
GET /api/search
```

参数：

| 参数      | 类型     | 必填 | 说明                 |
| ------- | ------ | -- | ------------------ |
| keyword | string | 是  | 查询关键词              |
| mode    | string | 否  | like / regex / fts |
| limit   | int    | 否  | 默认 200             |

返回：

```json
{
  "count": 123,
  "exists": true,
  "results": [
    {
      "path": "...",
      "name": "...",
      "size": 12345,
      "mtime": 1234567890
    }
  ]
}
```

---

## 2️⃣ 目录树接口

```
GET /api/tree?parent=/media
```

返回：

```json
{
  "directories": [...],
  "files": [...]
}
```

---

## 3️⃣ 存在性判断接口

```
GET /api/exists?keyword=xxx
```

返回：

```json
{
  "exists": true,
  "count": 5
}
```

---

# 🖥 七、Web 界面要求

页面包含：

* 搜索框
* 模式选择（like / regex / fts）
* 结果表格
* 显示数量
* 点击可复制路径
* 支持回车搜索

无需使用 Vue / React。

---

# ⚡ 八、性能要求

| 文件数  | 查询时间   |
| ---- | ------ |
| 50k  | < 20ms |
| 100k | < 50ms |

---

# 🔐 九、并发要求

* 支持 10 并发查询
* 使用 WAL 模式
* 查询与监听分线程

启用：

```sql
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;
```

---

# 🐳 十、Docker 要求

Dockerfile 必须：

* 使用 python:3.11-slim
* 暴露 8000 端口
* 支持挂载数据目录
* 支持挂载数据库目录

启动命令：

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

---

# 🛠 十一、配置文件

新增 config.yaml：

```yaml
root_path: "/data/media"
database_path: "./data/files.db"
scan_on_start: true
enable_watcher: true
max_results: 200
```

必须支持读取配置。

---

# 🧠 十二、容错机制

必须实现：

* 数据库损坏自动重建
* 定期每日校验任务（可选）
* 启动时检测监听失败并重试
* 正则错误捕获

---

# 📈 十三、扩展预留

必须预留接口支持：

* 文件类型过滤
* 文件大小范围过滤
* 排序（size / mtime）
* 分页

---

# 📦 十四、交付要求

Agent 必须输出：

1. 完整代码
2. requirements.txt
3. Dockerfile
4. README.md（部署说明）
5. 示例 API 调用说明

---

# 🎯 十五、最终效果

部署后：

```bash
docker run -d -p 8000:8000 \
-v /real/media:/data/media \
file_index_service
```

即可访问：

```
http://server:8000
```

得到一个 Linux 版轻量 Everything。
