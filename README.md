# llms_nsfw

基于 **LangGraph + 视觉大模型 + 结构化输出** 的图像内容审核服务,复刻 `uapis.cn` 的 `/image/nsfw` 接口,并带有 **可视化前端** 与 **MySQL 审核工作流**。

---

## 特性

- 视觉大模型 (Qwen-VL / 豆包 Vision / 任意 OpenAI 兼容多模态) 图像审核
- **Pydantic + `with_structured_output()`** 强约束 JSON,零解析异常
- **LangGraph 编排**:`detect → finalize → save`,天然可扩展
- **两条落库路径**:高置信度自动入库 / 低置信度入库待人工复核
- **MySQL 持久化** + 人工复核接口 (`PATCH /reviews/{id}`)
- **深色主题前端**:拖拽上传、URL 输入、结果卡片、进度条
- FastAPI + Uvicorn 一键启动

---

## 架构

```
┌─────────────┐   POST /image/nsfw (file | url)
│  Web / API  │ ─────────────────────────────────┐
│  Client     │                                    ▼
└─────────────┘                        ┌────────────────────────┐
                                        │  FastAPI (app/main.py) │
                                        │  - 上传/URL 抓取        │----数据清洗
                                        │  - 格式校验 + base64    │
                                        └───────────┬────────────┘
                                                    │
                                                    ▼
                                        ┌────────────────────────┐
                                        │  LangGraph (graph.py)  │
                                        │                        │
                                        │  ┌──────────┐          │
                                        │  │ detect   │  VLM 调用 │
                                        │  │ 结构化   │  Qwen-VL │
                                        │  └────┬─────┘          │
                                        │       ▼                │
                                        │  ┌──────────┐          │
                                        │  │ finalize │  阈值兜底 │
                                        │  └────┬─────┘          │
                                        │       ▼                │
                                        │  ┌──────────┐          │
                                        │  │ save     │  必落库   │
                                        │  └────┬─────┘          │
                                        └───────┼────────────────┘
                                                ▼
                             confidence ≥ 阈值 ─► status=auto_approved
                             confidence <  阈值 ─► status=pending_review
                                                     │
                                                     ▼
                                          PATCH /reviews/{id}
                                          approved / rejected
```

---

## 目录结构

```
llms_nsfw/
├── requirements.txt
├── .env.example
├── run.py                    启动入口
├── README.md
├── app/
│   ├── config.py             环境变量 (pydantic-settings)
│   ├── schemas.py            NSFWResult / NSFWResponse
│   ├── sql_schemas.py        SQLAlchemy ORM + engine/Session
│   ├── tools.py              LangChain tool: insert / query / update
│   ├── utils.py              图片下载 / 校验 / base64
│   ├── graph.py              LangGraph: detect → finalize → save
│   └── main.py               FastAPI 路由
└── web/
    ├── index.html            前端页面
    ├── style.css             深色主题
    └── app.js                前端逻辑
```

---

## 快速开始

### 1. 环境准备

```powershell
# Python >= 3.10
python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

### 2. 建库 (MySQL)

```sql
CREATE DATABASE langgraph_nsfw_agent
  DEFAULT CHARSET utf8mb4
  COLLATE utf8mb4_unicode_ci;
```

或一行命令:

```powershell
mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS langgraph_nsfw_agent DEFAULT CHARSET utf8mb4 COLLATE utf8mb4_unicode_ci;"
```

表结构由 `app/sql_schemas.py:init_db()` 在启动时自动创建。

### 3. 配置

```powershell
Copy-Item .env.example .env
```

编辑 `.env`:

```env
# LLM 配置 (OpenAI 兼容接口)
ARK_API_KEY=sk-xxxxxxxxxxxxxxxx
ARK_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
ARK_VISION_MODEL=qwen-vl-plus

# 数据库
DB_URL=mysql+pymysql://root:yourpassword@127.0.0.1:3306/langgraph_nsfw_agent?charset=utf8mb4

# 审核策略
SAVE_CONFIDENCE_THRESHOLD=0.85

# 服务端口
APP_HOST=0.0.0.0
APP_PORT=8000
```

### 4. 启动

```powershell
python run.py
```

- 前端页面:http://localhost:8000/
- Swagger 文档:http://localhost:8000/docs
- 健康检查:http://localhost:8000/health

---

## API

### POST `/image/nsfw` — 检测图片

**请求 (multipart/form-data,二选一)**

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| `file` | file | 图片文件,支持 JPG/PNG/GIF/WebP,≤ 20MB |
| `url`  | string | 图片 URL |

**响应 200**

```json
{
  "is_nsfw": false,
  "nsfw_score": 0.03,
  "normal_score": 0.97,
  "label": "normal",
  "risk_level": "low",
  "suggestion": "pass",
  "confidence": 0.92,
  "reason": "画面为自然风景,无违规元素",
  "inference_time_ms": 830,
  "status": "auto_approved",
  "saved_id": 42
}
```

### GET `/reviews` — 查询记录

Query 参数:

| 参数 | 说明 |
| --- | --- |
| `status` | 过滤状态: `auto_approved` / `pending_review` / `approved` / `rejected` |
| `is_nsfw` | true / false |
| `limit` | 1-200,默认 20 |

### PATCH `/reviews/{id}` — 人工复核

```json
{
  "status": "approved",
  "reviewer": "alice",
  "review_note": "复核确认无违规"
}
```

`status` 必须是 `approved` 或 `rejected`,会写入 `reviewed_at`。

---

## 数据库 Schema

表 `nsfw_detection_data`:

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INT PK | 自增 |
| image_url | VARCHAR(1024) | 图片 URL,可空 |
| is_nsfw | BOOL | 是否违规 |
| nsfw_score | FLOAT | 违规置信度 |
| normal_score | FLOAT | 正常置信度 |
| label | VARCHAR(32) | nsfw / normal |
| risk_level | VARCHAR(16) | low / medium / high |
| suggestion | VARCHAR(16) | pass / review / block |
| confidence | FLOAT | 模型总置信度 |
| reason | VARCHAR(512) | 判定原因 |
| inference_time_ms | INT | 推理耗时 |
| **status** | VARCHAR(32) | auto_approved / pending_review / approved / rejected |
| reviewer | VARCHAR(64) | 复核人 |
| review_note | VARCHAR(512) | 复核备注 |
| created_at | DATETIME | 创建时间 |
| reviewed_at | DATETIME | 复核时间 |

---

## 关键实现

### 结构化输出 (`app/schemas.py` + `app/graph.py`)

```python
class NSFWResult(BaseModel):
    is_nsfw: bool
    nsfw_score: float = Field(ge=0, le=1)
    label: Literal["nsfw", "normal"]
    risk_level: Literal["low", "medium", "high"]
    suggestion: Literal["pass", "review", "block"]
    confidence: float = Field(ge=0, le=1)
    reason: str

llm = ChatOpenAI(...).with_structured_output(NSFWResult)
result: NSFWResult = llm.invoke([system_msg, human_msg_with_image])
```

VLM 直接输出符合 schema 的对象,无需 JSON 解析。

### LangGraph 流程 (`app/graph.py`)

```python
g = StateGraph(GraphState)
g.add_node("detect", detect_node)
g.add_node("finalize", finalize_node)
g.add_node("save", save_node)
g.add_edge(START, "detect")
g.add_edge("detect", "finalize")
g.add_edge("finalize", "save")
g.add_edge("save", END)
```

`save_node` 内部按 `confidence` 决定 `status`:

```python
if r.confidence >= settings.save_confidence_threshold:
    status = "auto_approved"
else:
    status = "pending_review"
```

### 落库工具 (`app/tools.py`)

用 `@tool` 装饰的函数既能在 graph 里直接 `.invoke(...)`,也能未来挂到 agent 里让 LLM 自己调用:

- `insert_nsfw_detection_data`
- `query_nsfw_detection_data`
- `update_review_status`

---
###使用效果

![alt text](42843a331f827c751755e4cc0fbb6258.png)

## License

MIT
