# 前后端分离架构演进方案

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现
> 性质：架构演进规划稿（待评审拍板，非实施任务书）
> 关联：当前 v0.8.0（Streamlit 服务端渲染单进程 + JWT 令牌认证 v0.5.1）
> 日期：2026-10-22

---

## 1 背景与演进动机

### 1.1 现状

- **形态**：Streamlit 服务端渲染（SSR）单进程应用——页面脚本（`web/pages/*`）与业务模块（`agent` / `retrieval` / `document` / `auth` / `db`）**同一 Python 进程函数直调**，不走 HTTP API；
- **认证**：JWT 令牌认证已落地（v0.5.1）——`web.auth_jwt.create_token` 签发 HS256 令牌，`bootstrap.current_user` 每次页面运行无状态校验；但令牌承载于 `st.session_state`（Streamlit 会话内），**未走 HTTP `Authorization` 头**，JWT 无状态优势未完全释放。

### 1.2 演进动机

| # | 动机 | 说明 |
|---|---|---|
| 1 | JWT 无状态真正落地 | 令牌改由前端持有、每次请求经 HTTP 头携带，服务端鉴权中间件统一校验——这是 JWT 的标准用法 |
| 2 | 流式交互与并发 | SSR 单进程串行处理，SSE（Server-Sent Events 服务端推送流）在独立 API 服务上更利于多用户并发问答 |
| 3 | 答辩 / 论文亮点 | 「架构演进能力」——同一业务内核，从 SSR 平滑演进到前后端分离，可作为论文系统设计章节的深度素材 |
| 4 | 可维护性 | 前端与后端解耦后，UI 迭代不影响业务链路，业务模块可独立测试 |

---

## 2 现状可复用资产盘点

演进**不重写业务内核**，以下模块原样复用：

| 模块 | 复用方式 | 备注 |
|---|---|---|
| `agent/graph.py` | 后端问答核心（build_graph / stream_answer 双通道流式） | 直接 import |
| `retrieval/` `qa/` `guard/` | 检索 / 生成 / 拒答 | 直接 import |
| `document/` | 上传 / 切分 / 向量化 / 入库 / 删除 | 直接 import |
| `db.py` | 会话 / 审计 / 检查点 | 直接 import |
| `auth.py` | 登录 / 注册 / 权限 / 可见性 | 直接 import |
| `web/auth_jwt.py` | **签发 / 校验逻辑原样迁移**（create_token / verify_token） | 后端 API 层直接复用 |

> 即：**Streamlit 只被替换，业务内核一个函数都不改**——这是演进可行性的前提。

---

## 3 目标架构

```
┌─────────────────────────────┐          ┌────────────────────────────────────┐
│  前端 SPA（Vue 3 + Vite）     │          │  后端 API 服务（FastAPI）              │
│  ├─ 登录 / 问答 / 会话        │──HTTP──►│  ├─ /api/auth   （登录签发 JWT）        │
│  ├─ 管理端（文档/用户/空间/日志）│  JSON   │  ├─ /api/chat   （SSE 流式问答）       │
│  └─ JWT 存 localStorage，     │  +SSE   │  ├─ /api/sessions（会话历史）          │
│     请求带 Authorization 头    │         │  ├─ /api/docs   （上传/删除/列表）      │
└─────────────────────────────┘          │  └─ 鉴权中间件（Depends 校验 JWT + RBAC）│
                                         │  ┌───────────────────────────────┐   │
                                         │  │ agent / retrieval / qa /       │   │
                                         │  │ document / auth / db（原样复用） │   │
                                         │  └───────────────────────────────┘   │
                                         └────────────────────────────────────┘
                                                │  Chroma / SQLite / 文档文件
```

关键变化点：

1. **通信方式**：函数直调 → HTTP/JSON + SSE；
2. **JWT 承载**：`session_state` → `Authorization: Bearer <token>`（登录响应返回 token，前端持有）；
3. **鉴权位置**：`bootstrap.current_user`（页面内）→ 后端统一鉴权中间件（FastAPI `Depends`）。

---

## 4 技术选型（推荐 + 备选）

| 角色 | 推荐 | 推荐理由 | 备选 |
|---|---|---|---|
| 后端框架 | **FastAPI** | 异步原生、SSE/流式响应成熟（`StreamingResponse`）、自动 OpenAPI 文档、与现有 Python 业务模块零障碍复用 | Flask（同步，SSE 需额外处理） |
| 前端框架 | **Vue 3 + Vite + Element Plus（v1.1 定稿）** | 中文生态成熟、模板语法接近 HTML 上手快、Element Plus 企业级组件契合智能绿设计语言；SSE 流式渲染与状态管理成熟（Pinia） | React 18 + Vite + Ant Design |
| 请求 / 状态 | axios + Pinia | 拦截器统一带 `Authorization: Bearer` + 401 处理；状态集中管理 | 原生 fetch |
| JWT 承载 | `Authorization` 头 + localStorage | 无状态标准用法；**HttpOnly Cookie 为安全备选**（防 XSS 窃取） | — |
| 部署 | 后端托管前端静态目录（同机单服务） | 零运维，延续嵌入式部署哲学 | Nginx 反代 + 双进程 |

> 选型原则：延续「单人毕设体量下开发效率优先」；后端必须能复用现有 Python 业务模块（排除 Node/Go）。**前端选型用户拍板：Vue 3 + Vite + Element Plus**（2026-10-22）。

---

## 5 演进阶段（渐进式，功能不中断）

### 阶段 1：后端 API 化（核心里程碑）

**目标**：业务内核暴露为 REST + SSE API，Streamlit 继续运行（双轨并存）。

| 接口 | 方法 | 鉴权 | 说明 |
|---|---|---|---|
| `/api/auth/login` | POST | 无 | `auth.login` → 签发 JWT → `{token, user}` |
| `/api/auth/register` | POST | 无 | `auth.register`（角色固定 employee，同现策略） |
| `/api/chat` | POST | Bearer | **SSE 流式**：复用 `stream_answer` 双通道，逐块推送 `event: token`，终态推 `event: final`（route / citations） |
| `/api/sessions` | GET | Bearer | `db.list_sessions`（按 user_id 过滤） |
| `/api/sessions/{id}/history` | GET | Bearer | `db.get_history` |
| `/api/docs` | GET/POST/DELETE | Bearer + admin | `list_sources` / 上传入库 / `delete_by_source` |
| `/api/admin/users` | GET | Bearer + admin | 用户表 + 可见性矩阵 |
| `/api/admin/spaces` `/logs` | GET | Bearer + admin | 空间列举 / 日志解析 |

**改动清单**：
- 新增 `src/api/` 目录：`app.py`（FastAPI 入口）、`auth.py`（`get_current_user` Depends）、`chat.py`（SSE）、`docs.py`、`admin.py`；
- `web/auth_jwt.py` 迁移为 `src/api/auth_jwt.py` 或保留并双端 import（Streamlit 与 API 共用同一签发/校验，令牌互认）；
- 保留 `src/web/` 原样——Streamlit 与 API 同时可登录（同一 JWT 密钥，双端令牌互通）。

**验收**：`curl` 登录 → 拿 token → `Authorization` 头调 `/api/sessions`；SSE 流式输出逐块到达；pytest 新增 API 层用例（httpx TestClient，离线模式）。

### 阶段 2：前端 SPA 化

**目标**：Vue 3 重构四个视图，对接阶段 1 API。

| 视图 | 对接 API | 关键交互 |
|---|---|---|
| 登录 / 注册 | `/api/auth/*` | 登录响应存 token → 路由守卫 |
| 问答 | `/api/chat`（SSE） | `ReadableStream` 解析 `event: token` 逐字渲染 + 引用卡 `:target` 高亮 |
| 会话列表 | `/api/sessions*` | 续聊绑定 thread_id |
| 管理端 | `/api/docs` `/api/admin/*` | 上传 / 授权 / 空间 / 日志 |

**改动清单**：
- 新增 `frontend/`（Vite + Vue 3 + Element Plus + Pinia），设计令牌从 `web/design.py` 抽取为前端 CSS 变量（沿用智能绿体系）；
- 流式问答组件：SSE 增量 → 状态更新（复用现有 IDE 块式消息流视觉）；
- 路由守卫：无 token / token 过期 → 跳登录（401 统一处理）。

**验收**：前端完成登录 → 提问 → 流式回答 → 引用跳转全链路；管理端权限边界与现一致（admin 专属页面前端路由 + 后端鉴权双保险）。

### 阶段 3：收尾与切换

- **鉴权中间件加固**：全接口 `Depends(get_current_user)` + RBAC 矩阵（与 `auth.has_permission` 对齐）；
- **安全**：CORS 白名单、`JWT_SECRET` 生产强制、可选 HttpOnly Cookie 方案；
- **部署**：后端托管 `frontend/dist` 静态目录，单服务启动（`uvicorn src.api.app:app`）；
- **切换策略**：Streamlit 保留为「管理 CLI 形态」或下线；双轨共存期文档标注。

> **✅ v1.2 已执行「下线」分支（2026-10-22）**：`src/web/` 全目录与 `.streamlit/` 已删除，streamlit 依赖移除；`web/auth_jwt` 权威实现上移 `src/api/auth_jwt.py`、`web.bootstrap.stream_answer` 内聚进 `api/chat.py`——本方案 §4/§5 中「双轨并存 / 保留 src/web」的共存期描述就此**历史化**，当前**唯一 Web 形态**为 FastAPI :8000 + Vue SPA。回归 pytest 86/86 全绿。

---

## 6 关键设计细节

### 6.1 SSE 流式协议（`/api/chat`）

```
POST /api/chat  {Authorization: Bearer <token>}
Request : {"question": "...", "thread_id": "..."}
Response: text/event-stream
  event: token
  data: {delta: "试用期不超过六"}
  event: token
  data: {delta: "个月"}
  event: final
  data: {"route": "kb", "answer": "…", "citations": [{no, source, section}], "score": 0.9993}
```

- 拒答 / 工具 / 闲聊分支：仅发一条 `final`（无 token 事件），前端据此渲染 a-foot 路由信息；
- 与 `stream_answer`（messages 流式增量 + values 终态）一一对应，**业务逻辑零改动**。

### 6.2 JWT 承载迁移

| 现状（SSR） | 目标（前后端分离） |
|---|---|
| 签发后存 `st.session_state["jwt_token"]` | 登录响应 `{token, user}`，前端存 localStorage |
| 每次页面运行服务端 `verify_token` | 每次请求带 `Authorization: Bearer`，后端 `Depends(get_current_user)` 校验 |
| 过期自动登出（页面守卫） | 401 → 前端路由跳登录 |

> `create_token` / `verify_token` **双端共用同一函数与密钥**——Streamlit（共存期）与 API 登录互认，过渡零成本。

### 6.3 鉴权矩阵（与现 RBAC 对齐）

| 接口组 | admin | employee |
|---|---|---|
| auth / chat / sessions | ✓ | ✓ |
| docs（上传/删除） | ✓ | ✗ |
| admin/* | ✓ | ✗ |

---

## 7 兼容与回退策略

- **阶段 1 天然双轨**：API 服务独立端口启动，Streamlit 原样可用——任一时刻可停止演进，不影响现系统；
- **JWT 互认**：双端共享 `auth_jwt` 与 `JWT_SECRET`，登录态可在 Streamlit 与 API 间等价转换；
- **回退**：前端 SPA 未完成时，后端 API 可作为 CLI 之外的第二入口（curl / Postman 演示），不作为系统回归风险。

---

## 8 论文 / 答辩关联

| 论文章节 | 可用素材 |
|---|---|
| 系统设计·架构 | 「同一业务内核的两种形态」——SSR（v0.8.0）与前后端分离（演进后）对比图与决策依据 |
| 系统实现·认证 | JWT 从「会话内校验」到「HTTP 头鉴权中间件」的落地对比，突出无状态认证标准用法 |
| 测试章节 | API 层离线测试（TestClient）+ 流式 SSE 用例，扩展测试用例说明书 TC 编号 |
| 总结·展望 | 「演进能力」作为系统可扩展性证据（架构说明书 §6 可扩展性从「设计中」→「已实现」） |

---

## 9 风险与工作量评估

| 风险 | 影响 | 缓解 |
|---|---|---|
| 前端工程量 | 阶段 2 最大投入 | 复用 Element Plus 组件 + 现设计令牌；四视图逐一推进 |
| SSE 兼容性 | 浏览器 / 代理差异 | 后端 `text/event-stream` 标准实现 + 前端 ReadableStream 兜底轮询 |
| 测试覆盖 | API 层新增用例 | 全离线 TestClient（复用 `tests/conftest.py` 离线 fixture） |
| 双轨期一致性 | 两端 UI 差异 | 阶段 3 才切换，共存期以 API 为准 |

> 工作量（相对顺序）：阶段 1 ≈ 后端 API + 用例；阶段 2 ≈ 前端四视图；阶段 3 ≈ 鉴权加固 + 部署。

---

## 10 待拍板决策点

1. **是否实施**：作为论文展望章节素材（仅出方案）还是实际落地（建议至少到阶段 1，答辩可现场演示 API + JWT 头鉴权）；
2. **前端选型**：~~React + Ant Design（推荐）或 Vue 3 + Element Plus~~ → **已拍板 Vue 3 + Vite + Element Plus**（2026-10-22）；
3. **阶段节奏**：是否与论文写作并行（方案文档先入库，论文引用「演进设计」）。
