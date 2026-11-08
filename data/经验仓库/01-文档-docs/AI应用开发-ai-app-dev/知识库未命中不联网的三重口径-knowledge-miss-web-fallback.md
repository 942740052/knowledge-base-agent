# 知识库未命中却不联网：路由类型 × 联网开关 × 种子版本三重叠

> 沉淀日期：2026-10-24 ｜ 项目：企业知识库 Agent（RAG + LangGraph） ｜ 版本：v1.9.1
> 关键词：`route=fallback`、`hybrid`、`web_search`、`seed_version`、Tavily、种子升级不覆盖用户改动

## 1. 现象

用户提问知识库外的实时问题（示例：「LPL 2025 全球总决赛 10 月 24 日凌晨一点的比赛」），系统只回：

- 第一句：「知识库中暂无相关内容」
- 中间：一段通用知识回答
- 结尾：「以上内容不来自企业知识库，仅供参考」

**完全没有联网**。界面底部还能看到智能体是「深度推理」、模型正常，因此第一反应容易误判为「搜索工具坏了」或「模型不会用工具」。

## 2. 根因：三重口径叠加，缺一不可

| # | 层 | 事实 | 后果 |
|---|---|---|---|
| 1 | **数据层** | 四个内置智能体全部 `agent_type='rag'`、`web_search=0` | 智能体从未被赋予联网能力 |
| 2 | **路由层** | `classify_node` 只在 `agent_type == "hybrid" and web_enabled` 时才转 `web_node` | `rag` 类型下低分只走 `fallback`（通用知识兜底） |
| 3 | **外部能力层** | `TAVILY_API_KEY` 未配置 | 即使路由到 `web`，工具也只返回「未启用」提示 |

关键认知：**代码能力早已存在**（`hybrid` 类型 + `web_node` + `web_search` 工具在更早版本就已实现），问题只是「默认数据没打开」。所以这不是功能缺失，而是**默认值配置问题**。

## 3. 排查顺序（可复用）

按「数据 → 路由 → 外部依赖」自下而上查，比先怀疑模型/工具高效得多：

1. **直接读库**：`list_agents()` 打印每个内置智能体的 `agent_type / web_search / strict_kb / seed_version`。
   - 若全是 `rag` / `web_search=0` → 命中数据层。
2. **读路由分支**：确认低分时的分支优先级（任一 RAG 项目都应有明确顺序）：
   附件在场 → kb；@ 限定且有结果 → kb；`strict_kb` → refuse；`hybrid + web_enabled` → web；`not scored` → refuse；否则 → fallback。
3. **查外部依赖**：`os.getenv("TAVILY_API_KEY")` 是否为空；直接 POST 一次搜索 API 验证密钥有效性（不要只靠工具返回值判断）。
4. **确认进程环境变量**：写完系统/用户环境变量后，**已启动的进程读不到新值**——必须重启服务。

## 4. 修复模式：种子版本号驱动升级

内置数据（内置智能体 / 内置模板）一旦发布就给用户可编辑，因此**不能直接改种子字典了事**，否则老库不会更新。

采用 `seed_version` 分级升级：

```python
# 幂等键：name + is_builtin=1
if row is None:                      # 新库：按最新种子 INSERT（写入 seed_version=N）
elif (row["seed_version"] or 0) < 3:  # 很老的行：补齐全部行为列，置 N
elif (row["seed_version"] or 0) == 3: # 较新的行：只改本次涉及的列，置 N
    # 例：UPDATE agent SET agent_type=?, web_search=?, seed_version=4 WHERE id=?
```

三条铁律：

1. **只覆盖行为列**（如 `agent_type` / `web_search` / `temperature` / `max_tokens`），
   **绝不覆盖** `name` / `description` / `prompt` / `bindings` —— 那是用户的人设。
2. **不要用 `INSERT OR REPLACE`**：会连用户改过的 prompt 一起洗掉。
3. **每一版升级写独立分支**，不要合并成一个大 UPDATE——否则未来新增字段时无法判断哪些行已升过。

## 5. 修复后必须做的验证

| 验证 | 口径 |
|---|---|
| 数据迁移 | 逐行打印四个内置智能体的 `agent_type / web_search / strict_kb / seed_version` |
| 路由生效 | 用**非离线**真实请求跑 SSE，断言 `final.route == "web"` |
| 严格模式未被误伤 | 「知识库问答」（`strict_kb`）必须仍 `route=refuse`，不能因为改默认值而变成联网 |
| 来源可辨 | 回答正文应有 `[1][2]` 编号；前端应有「联网检索」徽标 |
| 密钥有效性 | 直接 POST 搜索 API 验证，不只看工具返回值（未配 key 与 key 失效返回文案可能相似） |
| 回归 | pytest 全量通过，且新增「升级不覆盖用户 prompt」的用例 |

## 6. 体验层配套：回答来源徽标

「不联网」的体感一半来自**不透明**。即使路由正确，用户也不知道这次回答来自库内、联网还是模型常识。

做法：SSE 终态事件（`final`）里本来就有 `route` 字段，前端按它渲染胶囊徽标：

| route | 文案 |
|---|---|
| `kb` | 知识库依据 |
| `web` | 联网检索 |
| `fallback` | 通用知识 · 知识库未命中 |
| `refuse` | 未作答 · 知识库无相关内容 |
| `direct` / `casual` | 通用对话 / 闲聊 |
| `tools` | 工具调用 |

要点：**新增路由值必须同步补映射表**，否则会回落到默认项（如 `direct`）造成来源误标。

## 7. 一句话结论

> 「知识库没命中就不联网」通常不是搜索工具坏了，而是**内置智能体的 `agent_type` 还是 `rag`**；
> 修的时候要同时动**数据（种子升级）+ 路由（确认分支优先级）+ 外部密钥（重启进程）**三层，
> 并且种子升级只能碰行为列、不能洗用户人设。
