# 智能体差异化要落在行为列而不是名字

> 创建日期：2026-10-24
> 最后更新：2026-10-24
> 关联模块：AI应用开发

---

## 一、背景

产品里有 4 个内置智能体（快速问答 / 深度推理 / 知识库问答 / 数据分析师），名字、图标、人设提示词各不相同，看起来像 4 个能力。用户实测「深度推理」后质疑：**「这回答的程度不像深度推理啊，我很怀疑其余的是不是也是如此」**——截图里是一段 60 字左右的「知识库暂无相关内容 + 一句结论 + 提醒」。

排查结论：4 个智能体确实只差 `name/icon/prompt`，**运行时行为几乎完全一致**。本经验沉淀「内置智能体差异化」的排查与落地方法，以及本轮顺带挖出的两个更致命的坑（免费模型空响应、DB 默认模型行覆盖 `.env`）。

---

## 二、核心经验

### 2.1 先查「共享提示词」，再查「配置差异」

智能体回答趋同，通常不是模型不听话，而是**所有智能体走了同一个兜底分支，且该分支的提示词硬编码了长度上限**。

本轮三层根因：

| 层 | 根因 | 现象 |
|---|---|---|
| ① 共享提示词 | `_FALLBACK_SYSTEM` 写死「不超过 150 字」 | 知识库未命中时全部走 fallback，被统一压成短答 |
| ② 配置未落到生成层 | `mode=reasoning` 只决定「是否走改写节点」 | 推理模式对最终回答深度**零影响** |
| ③ 种子同质 | 4 个种子只差 name/icon/prompt | `max_tokens`、严格库开关、工具/技能完全一致 |

**排查顺序**：先抓 `messages[0].content`（system 实际内容），再看路由分支，最后才看种子配置。**提示词里的一句「不超过 N 字」足以抹平后面所有差异化设计。**

### 2.2 差异化必须落在「行为列」，且每列都能被用户感知

| 维度 | 落点 | 用户可感知的差异 |
|---|---|---|
| 长度预算 | `max_tokens`（reasoning 默认 2048）+ 兜底提示词分支 | 短答 vs 长篇结构化作答 |
| 作答结构 | 推理脚手架注入 kb / fallback / web / direct / tools 全部节点 | 结论式 vs 「拆解 → 分步 → 结论」 |
| 检索边界 | `strict_kb`（未达重排阈值直接拒答，不兜底、不转网） | 通用知识兜底 vs 严格拒答文案 |
| 能力面 | `tools` / `skills` / `mcp_servers` | 能否查环境数据、能否出表格 |
| 采样 | `temperature` / `top_p` | 稳定复述 vs 发散分析 |

**验收标准**：同一问题分别问 4 个智能体，`route`、字数、回答形态三者至少两项肉眼可区分；只改名字/人设不算差异化。

### 2.3 免费模型的「正常结束但 0 token」必须显式护栏

现象：`route=fallback`，但 `answer=""`，**日志无异常**。in-process 复现正常，走 API 偶发空白。

根因：部分免费额度模型（如 `kimi-k3-free`）会正常结束流式响应却返回 0 个 token，与 `max_tokens` 参数无关（实测同参数一次 156 字 / 一次 0 字）。

护栏做法：

```python
for attempt in range(retries + 1):
    parts = []
    try:
        for chunk in stream_answer(model, messages):
            parts.append(chunk)
    except Exception:
        return "".join(parts) + INTERRUPTED_SUFFIX
    if parts:
        return "".join(parts)
    if attempt < retries:
        log.warning("模型空响应（第 %d 次），重试一次", attempt + 1)
return EMPTY_ANSWER_MESSAGE   # 可感知提示，绝不返回空串
```

**关键**：空串不能当正常回答返回前端（表现为「点不动/无回答」）；重试 1 次覆盖瞬时故障，连续空则返回明确文案并引导换模型。

### 2.4 DB 默认模型行会静默覆盖 `.env`

模型优先级链：显式 `model_id` → 智能体 `model_config_id` → **DB 默认行** → `.env` 全局配置。

坑：`.env` 里配了稳定的 `deepseek-chat`，但管理页新建过一条默认模型配置（`kimi-k3-free`），对话实际走 DB 默认行——**`.env` 看起来完全无效**。

排查口径：

1. 先查 DB：`SELECT id, model_name, is_default FROM model_config`；
2. 再看 `/api/models` 返回的实际生效模型；
3. 最后才怀疑 `.env` 读取。

**规避**：生产默认行必须与 `.env` 同源且质量达标；免费模型只作为可选项，不设默认。

### 2.5 用「同题对照矩阵」验收，而不是「能回答就行」

同一问题（知识库未命中）的实测矩阵：

| 智能体 | route | 字数 | 形态 |
|---|---|---|---|
| 快速问答 | fallback | 121 | 一句结论 + 一句要点 |
| 深度推理 | fallback | 1624 | 结论 → 拆解 → 分步分析（含依据）→ 表格 |
| 知识库问答 | refuse | 70 | 严格拒答文案 |
| 数据分析师 | fallback | 1903 | 问题拆解 + 口径/表格化分析 |

矩阵直接写进设计文档与 README，作为下一轮的回归基线。

### 2.6 种子升级要「只补行为列」，不覆盖用户改过的人设

老库升级用 `seed_version` 分支：`< 3` 时只 `UPDATE` 行为列（mode/agent_type/temperature/max_tokens/tools/skills/strict_kb 等），**不动用户可能改过的 name/description/prompt/bindings**。否则一次版本升级把用户自定义的人设全部冲掉。

### 2.7 两个布尔/枚举开关表达同一件事时，必须收敛为单一事实来源

同一能力被两个配置项各读各的，必然出现「关了没关」「选了没生效」的自相矛盾。本轮实例：`agent_type`（rag/web/hybrid）与 `web_search`（布尔）都影响联网。

三处口径必须一致（只改一处会留漏洞）：

| 层 | 做法 |
|---|---|
| 写入校验 | 用「库中现值 + 本次改动」合并后判定，非法组合 400；**PATCH 必须合并现值**，否则「只改类型」或「只关开关」总有一条能绕过 |
| 运行时读取 | 读侧归一化（`web_enabled = web_search or agent_type in (web, hybrid)`），兼容历史脏数据，不依赖用户重新保存 |
| 前端交互 | 类型切换时自动置开并锁定开关（`disabled` + 视觉降级），把「不可能的组合」在 UI 上直接堵死 |

验收要覆盖三种绕过路径：新建非法组合 / PATCH 只改类型 / PATCH 只关开关。

---

## 三、实践示例

```python
# 推理脚手架：一个常量，注入所有作答节点（避免只改 kb 分支的漏改）
_REASONING_DIRECTIVE = (
    "\n\n【深度推理要求】\n"
    "1. 先拆解问题：明确目标、约束与子问题；\n"
    "2. 分步推理：每一步给出依据（知识库内容或通用原理）；\n"
    "3. 结构化结论：给出可执行结论，并标注假设与不确定性。"
)

def _sys(text: str) -> str:
    return text + _REASONING_DIRECTIVE if reasoning else text
```

```python
# strict_kb 短路必须放在「hybrid 转全网」判断之前
if strict_kb:
    return {"route": "refuse", "context": [], "strict_refuse": True}
if agent_type == "hybrid" and web_enabled:
    return {"route": "web"}
```

```python
# 读写分层的坑：reasoning 不设 max_tokens 时补默认值，防止长答被截断
if agent and agent.get("mode") == "reasoning" and "max_tokens" not in overrides:
    overrides["max_tokens"] = 2048
```

---

## 四、踩坑记录

| 问题 | 原因 | 解决方案 |
|------|------|---------|
| 4 个智能体回答几乎一样 | 兜底提示词硬编码 150 字 + `mode` 未影响生成层 + 种子同质 | 兜底提示词分支 + 推理脚手架注入全部节点 + 种子按行为重写 |
| 推理智能体长答被截断 | 模型默认 `max_tokens` 偏小 | reasoning 未显式配置时补 2048 |
| 偶发空白回答，日志无异常 | 免费模型正常结束但返回 0 token | `stream_answer_safe` 空响应重试 + 可感知兜底文案 |
| `.env` 模型配置不生效 | DB 默认模型行优先级高于 `.env` | 先查 DB 默认行，再把默认行切到稳定模型 |
| 升级后用户自定义人设被覆盖 | 种子升级整行 UPSERT | `seed_version` 分支只 UPDATE 行为列 |
| 只测「能回答」漏掉差异化 | 无对照验收 | 同题 4 智能体矩阵（route/字数/形态）写入文档 |
| 关了联网开关仍联网 / 选了 hybrid 却是 rag | `agent_type` 与 `web_search` 两套开关各自读取，无一致性约束 | 类型为唯一事实来源：写入侧合并现值 400 + 读侧归一化 + 前端切换即锁定开关 |

---

## 五、关联资源

- 相关项目：`d:\学习\企业知识库Agent-knowledge-base-agent`
- 相关文档：`docs/设计-design/详细设计说明书-lld.md`（v1.8.3 小节：三条根因 + 修复点 + 验收矩阵）
- 相关代码：`src/agent/graph.py`（推理脚手架 / strict_kb 短路）、`src/qa/generator.py`（空响应护栏）、`src/api/chat.py`（reasoning 默认 max_tokens）
- 相关测试：`tests/test_api.py::TestAgentDifferentiationV183`、`tests/test_agent_tools.py`（空响应重试）

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-10-24 | 初始创建（v1.8.3 智能体行为差异化沉淀） |
| 2026-10-24 | 补充 2.7 双开关收敛为单一事实来源（v1.8.4 类型×联网联动校验）+ 踩坑记录一行 |
