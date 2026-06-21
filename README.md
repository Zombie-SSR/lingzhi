# 聆知 Lingzhi

一款 AI 驱动的情绪匿名社交 Web 应用。用户先写下此刻的感受，系统将文字转成结构化情绪向量，再按情绪分布、正负向、唤醒程度和强度匹配同频用户，最终进入匿名实时对话。

> 当前仓库是可运行 MVP。存储采用单进程内存状态，适合比赛演示；生产化时应将队列、会话和消息替换为 Redis + PostgreSQL。

## 在线演示

- 项目仓库：[Zombie-SSR/lingzhi](https://github.com/Zombie-SSR/lingzhi)
- Web 应用：[https://lingzhi-front.onrender.com](https://lingzhi-front.onrender.com)
- 后端 API：[https://lingzhi-1.onrender.com](https://lingzhi-1.onrender.com)
- 健康检查：[https://lingzhi-1.onrender.com/api/health](https://lingzhi-1.onrender.com/api/health)
- API 文档：[https://lingzhi-1.onrender.com/docs](https://lingzhi-1.onrender.com/docs)

无需注册或测试账号。Render 免费实例休眠后首次访问可能需要等待服务启动。

## 核心流程

1. **情绪输入**：2-1000 字的自然语言，不要求用户先选标签。
2. **LLM 分析**：输出中文复合标签、解释、强度、正负向、唤醒度、关键词、8 维情绪分布和安全等级。
3. **同频匹配**：服务端计算情绪向量余弦相似度，并综合正负向、唤醒度和强度差异。
4. **匿名会话**：系统生成匿名昵称，消息通过 REST 写入、WebSocket 实时广播。
5. **无人兜底**：本地调试默认等待 12 秒，线上 Render 实装等待 45 秒；超时后接入明确标注的“演示搭档”，有第二个用户时优先真人匹配。
6. **异常降级**：LLM 超时、无密钥或 JSON 异常时，使用本地词典分析并在 UI 显式标注，核心流程仍可运行。

匹配分数：

```text
score = 情绪分布余弦相似度 × 0.65
      + 正负向接近度       × 0.15
      + 唤醒度接近度       × 0.10
      + 强度接近度         × 0.10
```

只有总分达到 `MATCH_MIN_SCORE`（默认 `0.72`）才会建立会话。队列中即使有人，低于阈值也会继续等待，不会强行匹配。

## 技术结构

```text
frontend/                    Next.js 14 + TypeScript
  app/page.tsx               输入、分析、匹配、聊天状态机
  components/EmotionCard     情绪画像可视化
  components/ChatRoom        匿名实时聊天
backend/                     FastAPI
  app/llm.py                 OpenAI / Anthropic 标准 HTTP 适配
  app/emotion.py             结构化分析、降级和匹配算法
  app/store.py               匹配队列、会话、消息、WebSocket
  app/main.py                API 路由
```

## 本地启动

环境要求：Python 3.11+、Node.js 20+。

### 1. 后端

```powershell
cd backend
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

API 文档：http://localhost:8000/docs

### 2. 前端

```powershell
cd frontend
Copy-Item .env.local.example .env.local
npm install
npm run dev
```

访问：http://localhost:3000

也可以在配置好 `backend/.env` 后执行：

```powershell
docker compose up --build
```

## LLM 配置

API Key、Base URL、模型名称和默认 provider 均配置在 `backend/.env`。`LLM_PROVIDER` 决定未指定 provider 时的后端默认值，修改环境变量后需要重启后端。

应用同时支持运行时切换：情绪输入页的 OpenAI / Anthropic 选择器会在 `POST /api/emotions/analyze` 请求中发送 `provider` 配置项，后端据此选择对应适配器。前端只发送 `openai` 或 `anthropic` 标识，API Key 始终只保存在后端环境变量中。该选择按浏览器保存、按请求生效，不修改全局环境变量，也不会影响其他用户。

切换优先级：

```text
请求中的 provider（前端配置项） > LLM_PROVIDER（后端环境变量默认值）
```

可通过 `GET /api/providers` 查看两个 provider 的模型名称及是否已配置；接口只返回布尔状态，不返回密钥。

### OpenAI 标准接口

```dotenv
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-5.5
EMOTION_FALLBACK_ENABLED=true
```

OpenAI 模式使用 Python SDK 的 Responses API：`client.responses.create(...)`。兼容 Responses API 的网关也可以通过 `OPENAI_BASE_URL` 接入。

### Anthropic 标准接口

```dotenv
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
ANTHROPIC_BASE_URL=https://api.anthropic.com
ANTHROPIC_MODEL=claude-haiku-4-5-20251001
EMOTION_FALLBACK_ENABLED=true
```

请求使用 Anthropic Messages API：`POST /v1/messages`，并发送 `x-api-key` 与 `anthropic-version` 标准请求头。

### 无密钥演示

```dotenv
LLM_PROVIDER=mock
EMOTION_FALLBACK_ENABLED=true
```

该模式用于本地 UI 和聊天流程演示，结果会显示“本地降级分析”。正式提交时应配置 OpenAI 或 Anthropic 密钥，证明真实 LLM 调用能力。

其他变量：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `MATCH_FALLBACK_SECONDS` | 本地默认 `12`；线上 `45` | 无真人时接入演示搭档的等待秒数；本地缩短时间便于调试，线上延长时间以优先等待真人 |
| `MATCH_MIN_SCORE` | `0.72` | 真人匹配最低同频分数，低于该值继续等待 |
| `CORS_ORIGINS` | `http://localhost:3000` | 允许的前端源，多个值用逗号分隔 |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | 前端访问的公开后端地址 |
| `BACKEND_URL` | `http://127.0.0.1:8000` | 未设置公开 API 地址时，Next.js 服务端代理目标 |

## API

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| `GET` | `/api/health` | 健康检查与当前 provider |
| `GET` | `/api/providers` | 返回可选模型及是否已配置，不暴露密钥 |
| `POST` | `/api/emotions/analyze` | 文字转结构化情绪 |
| `POST` | `/api/matches` | 入队、轮询或取得匹配 |
| `GET` | `/api/sessions/{id}` | 获取会话和历史消息 |
| `POST` | `/api/sessions/{id}/messages` | 发送消息 |
| `POST` | `/api/sessions/{id}/leave` | 退出并关闭一对一会话，通知对方 |
| `WS` | `/api/ws/{id}` | 实时接收会话消息 |

客户端使用浏览器生成的随机 `client_id`，不收集姓名、手机号、位置等真实身份字段。

## 稳定演示脚本

### 单人完整流程

1. 输入一段心情并查看 AI 情绪画像。
2. 点击“寻找同频的人”。
3. 本地调试等待约 12 秒、线上演示等待约 45 秒，随后进入明确标注的演示搭档会话。
4. 发送消息，确认实时消息和自动回复。

### 两位真人匹配

1. 打开普通窗口和无痕窗口，或点击右上角“新身份演示”。
2. 两边分别输入相近情绪，例如“工作压力很大，很焦虑”和“最近一直紧张，担心做不好”。
3. 第一边进入等待，第二边开始匹配后双方自动进入同一会话。
4. 两边互发消息，确认 WebSocket 实时展示。

## 公网部署

当前前后端均从 [GitHub 仓库](https://github.com/Zombie-SSR/lingzhi) 部署到 Render，分别运行在两个 Web Service 中。后端必须保持 **1 个 worker**，因为当前匹配队列、会话和消息保存在单进程内存中。

后端服务：

- Dockerfile：`backend/Dockerfile`
- 健康检查路径：`/api/health`
- 公网地址：`https://lingzhi-1.onrender.com`
- `CORS_ORIGINS=https://lingzhi-front.onrender.com,http://localhost:3000,http://127.0.0.1:3000`
- `MATCH_FALLBACK_SECONDS=45`
- 配置 `OPENAI_API_KEY`、`ANTHROPIC_API_KEY` 及上述 LLM 模型环境变量

本地 `backend/.env` 保持 `MATCH_FALLBACK_SECONDS=12` 以便快速调试；线上 Render 使用 `45`，无需修改仓库中的代码默认值。

前端服务：

- Root Directory / Docker Build Context：`frontend`
- Dockerfile：`frontend/Dockerfile`
- 健康检查路径：`/`
- 公网地址：`https://lingzhi-front.onrender.com`
- `NEXT_PUBLIC_API_URL=https://lingzhi-1.onrender.com`

`NEXT_PUBLIC_API_URL` 会在 Next.js 构建阶段写入浏览器代码，修改后需要清除构建缓存并重新部署前端。部署完成后，用两个独立浏览器验证分析、真人匹配、WebSocket 和演示兜底。

提交信息：

```text
代码仓库：https://github.com/Zombie-SSR/lingzhi
线上演示：https://lingzhi-front.onrender.com
后端 API：https://lingzhi-1.onrender.com
后端健康检查：https://lingzhi-1.onrender.com/api/health
测试账号：无需账号
特殊说明：线上等待约 45 秒会进入标注为“演示搭档”的兜底会话；本地调试默认等待约 12 秒
```

## 安全边界

- 明确自伤、自杀或伤害他人的即时表达会显示危机提示，但产品不做医学诊断。
- 当前 MVP 未实现内容审核、举报、拉黑、限流和持久化，不应直接作为开放社区长期运营。
- 正式上线应增加服务端审核、危机地区化资源、用户举报、会话退出、消息保留策略和隐私声明。

## 验证

```powershell
cd backend
pytest -q

cd ..\frontend
npm run build
```
