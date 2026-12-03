# GraphRAG Agent

GraphRAG Agent 是一个面向私有资料的全栈知识图谱问答工作台。上传文档后，系统在后台解析内容、构建实体关系图并建立检索索引。用户可以在浏览器中检查和编辑图谱，从一份文档或一个知识库中提问，并在支持引用的模式下查看回答关联的文档片段。

[界面预览](#界面预览) · [快速开始](#快速开始) · [使用流程](#使用流程) · [检索模式](#检索模式) · [项目结构](#项目结构)

## 界面预览

以下截图采集自本地运行的 React 前端和 FastAPI 后端。截图使用虚构的候选人资料，图谱、回答和引用展示使用项目内置的 Mock 流程。

### 知识库总览

在首页管理多个知识库，并查看文档数量、已索引数量和累计图谱节点。

![知识库总览，展示两个知识库的文档数量和索引状态](docs/screenshots/01-knowledge-bases.png)

### 文档库

在同一个知识库内上传、筛选和批量索引文档。已完成索引的文档可直接进入图谱或单文档问答。

![文档库，展示待索引和已索引文档及其操作入口](docs/screenshots/02-document-library.png)

### 知识图谱

按文档浏览实体和关系。选中节点后可查看其属性和关联实体，也可切换到编辑页修正节点与关系。

![知识图谱，展示候选人、技能与经历之间的关系](docs/screenshots/03-knowledge-graph.png)

### 知识库问答

勾选要参与检索的文档，设置检索模式后提问。回答通过 SSE 流式返回，引用卡片显示对应的文档和内容。

![知识库问答，展示两份已选文档、流式回答结果和引用卡片](docs/screenshots/04-knowledge-base-qa.png)

## 使用流程

1. **注册并配置凭据。** 登录后打开「设置 → API Key」，依次验证并保存 DeepSeek、MinerU 和 OpenRouter Embedding 的凭据。验证完成后可进入知识库。
2. **创建知识库并上传文档。** 支持 PDF、DOCX、XLSX、PPTX、HTML、TXT、Markdown 和 CSV，单文件上限 200 MB，每批最多上传 10 份。
3. **启动索引。** 在文档库点击「开始索引」或「批量索引」。进度页显示解析、Markdown 转换、分块、图谱抽取和向量化五个阶段。正在执行的任务可申请取消，任务会在阶段边界停止。
4. **查看图谱。** 打开已索引文档的知识图谱，通过节点搜索和关系探索检查抽取结果。有需要时可编辑节点、属性与关系。
5. **发起问答。** 从文档行进入单文档问答，或从侧栏打开「智能问答」，选择最多 10 份已索引文档做联合检索。已完成的问答可在历史中回看并提交反馈。

### 索引与多模态处理

```mermaid
flowchart LR
  Upload["文档上传"] --> Parse["文档解析"]
  Parse --> Markdown["Markdown 转换"]
  Markdown --> Chunk["分块和来源信息"]
  Chunk --> Graph["知识图谱抽取"]
  Graph --> Vector["向量化索引"]
  Graph --> Explore["图谱浏览和编辑"]
  Graph --> QA["单文档与知识库问答"]
  Chunk --> QA
  Vector --> QA
```

- PDF 优先使用 MinerU 结构化解析，解析失败时回退到本地文本提取。
- 结构化 PDF 分块可关联页面和媒体引用。表格处理保留结构化数据，图片处理按内容走 OCR 或视觉模型。媒体处理失败时，主索引流程可继续。
- DeepSeek 用于抽取实体与关系以及生成回答。OpenRouter 提供文本嵌入，向量写入 Milvus。SQLite 保存用户、知识库、文档、任务与问答等元数据。

## 检索模式

![KG-Only、RRF Agentic 和 Auto 的检索模式示意](docs/retrieval-modes.svg)

| 模式 | 检索方式 | 适用问题 |
| --- | --- | --- |
| **KG-Only**（`kg_only`） | 由问题命中的实体扩展至最多两跳，依据子图回答。返回图谱依据，引用列表为空。 | 实体关系、上下游依赖 |
| **RRF Agentic**（`agentic`） | 单文档最多拆成 3 个启发式子查询，执行向量、关键词与图谱召回，再通过倒数排名融合（RRF）排序。知识库问答逐文档检索关键词片段，缺少片段时回退到该文档的子图。 | 文档细节、复合问题、需要查看来源的问答 |
| **Auto**（`auto`） | 图谱节点数不超过 200 时使用 KG-Only，超过 200 时使用 Agentic。知识库场景按选中文档的节点数合计。 | 由系统按图谱规模选择策略 |

接口响应或 SSE 的 `done` 事件会在 `retrieval_mode_used` 返回实际模式。历史参数 `hybrid` 和 `semantic` 映射到 `agentic`。单文档 Agentic 在向量不可用时使用关键词与图谱召回。子查询拆分基于规则，模型负责根据检索上下文生成答案。

## 快速开始

需要 **Python 3.11+**、[uv](https://docs.astral.sh/uv/) 和 **Node.js 20+**。以下两个终端都从仓库根目录开始。

### 1. 启动后端

```bash
cd backend
cp -n .env.example .env
uv sync
uv run python -c 'import secrets; print(secrets.token_urlsafe(48))'
uv run python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
```

在 `backend/.env` 中将两条命令的输出依次填入 `SECRET_KEY` 和 `API_KEY_ENCRYPTION_KEY`。已有环境请沿用对应数据库的 Fernet 密钥，以便继续读取保存的凭据。

```bash
uv run uvicorn app.main:app --reload --host localhost --port 8001
```

- [后端健康检查](http://localhost:8001/api/v1/health)
- [Swagger API 文档](http://localhost:8001/docs)

### 2. 启动前端

```bash
cd frontend
npm ci
npm run dev
```

在浏览器中打开 Vite 输出的地址，默认是 [http://localhost:5173](http://localhost:5173)。开发时浏览器请求同源的 `/api`，Vite 将其代理到 `http://localhost:8001`。如果更换后端端口，同步修改 `frontend/vite.config.ts` 的代理目标。

### 3. 验证服务凭据

登录后在「设置 → API Key」为当前账号填写以下凭据，再上传一份可公开测试的文档开始索引。

| 凭据 | 用途 | 保存前验证 |
| --- | --- | --- |
| DeepSeek | 图谱抽取、问答和表格摘要 | Chat Completions 请求 |
| MinerU | PDF 结构化解析、OCR 与表格识别 | 提交测试 PDF 解析任务 |
| OpenRouter Embedding | 默认使用 `qwen/qwen3-embedding-8b`，PDF 图片处理也复用该凭据访问视觉模型 | Embeddings 请求 |

凭据在后端通过 Fernet 加密后写入 `user_api_keys`。状态接口只返回配置状态、验证时间和末四位提示。业务 API 在账号缺少已验证凭据时返回 `428 Precondition Required`。生产环境通过部署平台的 Secret 管理功能设置 `SECRET_KEY` 和 `API_KEY_ENCRYPTION_KEY`，并保管数据库对应的加密密钥。

### 常见问题

| 现象 | 检查项 |
| --- | --- |
| 前端请求报 502 或连接失败 | 先访问后端健康检查，确认后端监听在 Vite 配置的 `localhost:8001`。 |
| 登录后跳回设置或业务请求返回 428 | 确认 DeepSeek、MinerU、OpenRouter Embedding 均在当前账号下验证成功。 |
| 文档无法加入问答 | 在文档库检查索引状态，进入任务页查看失败阶段或完成索引。 |
| 回答没有原文引用 | 检查实际使用的模式。使用 RRF Agentic，并确认文档已完成索引及存在相关片段。 |

## 项目结构

| 路径 | 内容 |
| --- | --- |
| [`frontend/`](frontend/) | React、TypeScript、Vite、Tailwind CSS 和 D3。包含知识库、文档、索引、图谱和问答页面。 |
| [`backend/app/routers/`](backend/app/routers/) | FastAPI 路由。提供认证、凭据、文档、任务、图谱、问答、通知和 Webhook 接口。 |
| [`backend/app/services/`](backend/app/services/) | 解析、媒体处理、索引编排、图谱抽取、向量存储、检索和模型调用。 |
| [`backend/tests/`](backend/tests/) | API、凭据、文档解析、多模态处理、通知和检索模式测试。 |
| [`docs/`](docs/) | 产品设计、接口说明与实现记录。 |

本地默认使用 `backend/graphrag.db`。上传、分块、图谱、媒体和 Milvus 文件位于 `backend/storage/`，可通过 [环境变量模板](backend/.env.example) 中的路径配置调整。前端开发使用 Vite 代理。部署构建可设置 `VITE_API_BASE_URL`，例如 `https://api.example.com/api`。前后端跨域部署时，在 `CORS_ORIGINS` 中配置实际前端来源，并检查登录刷新所需的 Cookie 域和路径。

### API 入口

| 功能 | 端点 |
| --- | --- |
| 健康检查 | `GET /api/v1/health` |
| 注册与登录 | `POST /api/v2/auth/register`、`POST /api/v2/auth/login` |
| 知识库与上传 | `POST /api/v2/kbs`、`POST /api/v1/documents/upload` |
| 启动与查询索引 | `POST /api/v1/documents/{doc_id}/index`、`GET /api/v1/index/tasks/{task_id}` |
| 查看与编辑图谱 | `GET /api/v1/kg/{doc_id}`、`PATCH /api/v2/kg/{doc_id}` |
| 单文档与知识库问答 | `POST /api/v1/qa/query`、`POST /api/v2/qa/kb-query` |

索引成功和失败可通过站内通知查看，也可订阅 Webhook。请求结构以运行中的 Swagger 文档为准，设计背景可查阅 [后端接口规范](docs/backend-service-api-spec-v2.0.md)、[PDF 多模态解析](docs/pdf-multimodal-parsing-spec-v1.0.md) 和 [向量检索设计](docs/semantic-vector-retrieval-spec.md)。

## 开发验证

```bash
cd backend
uv run --extra test python -m pytest -q

cd ../frontend
npm ci
npm run build
```

后端测试使用临时 SQLite 和 Mock 服务。使用真实服务验证时，可在设置页配置自己的凭据，选一份小文档依次检查索引、图谱和带引用的问答。
