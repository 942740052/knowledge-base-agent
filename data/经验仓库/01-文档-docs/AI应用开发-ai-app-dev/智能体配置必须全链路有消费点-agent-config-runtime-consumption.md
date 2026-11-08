# 智能体配置必须全链路有消费点

> 创建日期：2026-10-24
> 最后更新：2026-10-24
> 关联模块：AI应用开发

---

## 一、背景

对齐 WeKnora「创建智能体」时，最容易交付的是**配置面板**：字段能填、能存、能回显，但对话时根本不用。用户一句「别只给我个样子空壳子」点破了本质——**配置项若没有运行时消费点，就是装饰品**。本经验沉淀一套可复用的「配置 → 存储 → 消费点」对齐方法。

---

## 二、核心经验

### 2.1 每个配置字段必须能回答「谁在运行时读它」

建表/写接口前，先列三列表格：

| 配置字段 | 存储位置 | 运行时消费点（函数 + 行为差异） |
|---|---|---|
| `mode=fast/reasoning` | `agent.mode` | `graph.py` 条件边：fast 跳过 rewrite 节点 |
| `agent_type=rag/web/hybrid` | `agent.agent_type` | `classify_node` 路由：web 直连 web_node、hybrid 未命中转网 |
| `kb_enabled=0` | `agent.kb_enabled` | 跳过检索，走纯对话 direct_node |
| `model_config_id` + 采样三参 | `agent.*` | `build_chat_model_from_config(overrides=...)` |
| `history_rounds` | `agent.history_rounds` | 取历史消息时截断轮数 |
| `tools` / `mcp_servers` | JSON 数组 | `get_tools_by_ids` / `load_mcp_servers` 装载，失败降级 `[]` |
| `skills` | JSON 数组 | `build_skill_prompt` 合并进 system prompt |
| `enabled=0` | `agent.enabled` | `/api/chat` 入口直接 400 |
| `attachment_enabled=0` | `agent.attachment_enabled` | 上传/引用附件 400 |
| `welcome_message` / `recommended_questions` | 文本/JSON | ChatView 空态渲染 |

**验收标准**：删掉该字段的消费代码，必须能说出哪条用户可见行为发生变化；说不出来就是空壳。

### 2.2 配置面板与后端能力必须同源下发，禁止前端硬编码

新增 `GET /api/agents/catalog` 返回 `{modes, agent_types, tools, skills, mcp_transports}`，全部直接引用后端的 `TOOL_CATALOG` / `SKILLS` 常量。前端只渲染、不维护第二份清单——否则后端加工具、前端仍显示旧列表，又变成「样子货」。

同理，工具箱页的「技能」分组也由 `/api/tools` 从 `agent/skills.py` 下发，而不是写死占位文案。

### 2.3 写入时校验，避免存进去的配置永远无法生效

- `model_config_id` 不存在 → 400（否则对话时才炸）
- `tools` / `skills` 含未注册 id → 400（否则静默忽略，用户以为生效了）
- `mcp_servers` 中 `transport=stdio` 缺 `command` → 400
- PATCH 空 body → 400（防止误清空整套配置）
- `mode` / `agent_type` 非法枚举 → 400

### 2.4 测试要断言「行为差异」，而不是断言「字段回显」

只测 POST 后 GET 能取回字段，等于没测。应断言：

- `agent_type=web` 时回答不依赖知识库（拒答口径不同）
- `skills=["table"]` 时 system prompt 包含表格技能段
- `enabled=0` 时对话返回 400
- `attachment_enabled=0` 时附件请求 400
- 非法工具 id 时 400

---

## 三、实践示例

```python
# 后端：能力目录与常量同源（不维护第二份清单）
from agent.tools import TOOL_CATALOG
from agent.skills import SKILLS

@router.get("/catalog")
def catalog(user: dict = Depends(get_current_user)):
    return {
        "modes": ["fast", "reasoning"],
        "agent_types": ["rag", "web", "hybrid"],
        "tools": TOOL_CATALOG,
        "skills": SKILLS,
        "mcp_transports": ["stdio", "sse", "streamable_http"],
    }
```

```python
# 图编排：配置以闭包注入，每个节点按配置改变行为
graph = build_graph(cfg, agent=agent_row)
# fast 模式跳过改写
if agent["mode"] == "fast":
    graph.add_edge(START, "classify")
else:
    graph.add_edge(START, "rewrite")
```

---

## 四、踩坑记录

| 问题 | 原因 | 解决方案 |
|------|------|---------|
| 工具箱「技能」页是空壳占位 | 前端写死「后续版本规划」，后端也没有技能清单接口 | 后端 `/api/tools` 增加 `skills` 分组（与 `SKILLS` 同源），前端按组渲染 |
| 智能体配置能存但不生效 | 只在 `agent` 表加列、CRUD 透传，`graph.py` 未读取 | 建立字段→消费点映射表，逐项在链路中接线并写行为断言 |
| 前端下拉选项和后端枚举不一致 | 前端硬编码模式/类型列表 | 新增 `/api/agents/catalog`，前端启动时拉取 |
| 老库升级后 SELECT 报 KeyError | 只改 `_DDL`，未处理已存在的表 | `init_db` 内 `PRAGMA table_info` + 幂等 `ALTER TABLE ADD COLUMN` |

---

## 五、关联资源

- 相关项目：`d:\学习\企业知识库Agent-knowledge-base-agent`
- 相关文档：`docs/设计-design/详细设计说明书-lld.md`（v1.8.2 小节：19 项配置 → 消费点表）
- 相关接口：`GET /api/agents/catalog`、`GET /api/tools`

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-10-24 | 初始创建（v1.8.2 智能体企业级配置对齐沉淀） |
