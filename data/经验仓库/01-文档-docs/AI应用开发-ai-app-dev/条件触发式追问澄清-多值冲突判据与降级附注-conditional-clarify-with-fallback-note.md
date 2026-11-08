# 条件触发式追问澄清：多值冲突判据、插入点与降级附注

> 沉淀时间：2026-11-06
> 项目：企业知识库 Agent（毕设）
> 版本：v1.21.0（FR-013 追问澄清 · 方案 B）

---

## 适用场景

RAG 问答系统里，用户问「差旅住宿标准是多少？」，而知识库里同时存在北京 650 元/晚、上海 900 元/晚两条都命中的片段——此时直接作答会被随机挑中一条，用户拿到的是**看起来对的错误答案**。这类「检索命中充分但取值冲突」的问题，靠提高拒答阈值解决不了（分数很高），靠 LLM 猜一条更危险。

正解是**追问澄清**：命中即阻断当前轮，只反问一句「您问的是北京还是上海的标准？」，不发答案、零引用、不调模型。

与「低分 → 澄清」策略不同（见同目录 `RAG拒答与澄清分流判据设计-rag-refuse-clarify-routing.md`），本文的触发条件是**多值冲突**而非命中不足，两者是互补关系，不要混用判据。

## 一、触发面要窄：多值冲突为主，缺参数白名单宁窄勿宽

两种触发，主次分明：

| 触发类型 | 判定条件 | 优先级 |
|---|---|---|
| 多值冲突（主） | 命中片段分数相近（最高分 ≥ 阈值），且同一限定维度出现 ≥2 个不同取值 | 先判 |
| 缺参数（次） | 命中充分，但问题缺少白名单里的关键参数槽 | 后判 |

缺参数白名单必须**宁窄勿宽**：只放真正会导致答非所问的槽位（标准 / 额度 / 上限 / 目标 / 比例 / 期限）。放宽到「对象 / 范围 / 时间」这类通用词，会把大量正常问题拖进反问，直接毁掉体验。

```python
PARAM_SLOTS = ("标准", "额度", "上限", "目标", "比例", "期限")
```

限定维度的取值词典同理，只枚举可穷举、边界清晰的值：

```python
QUALIFIER_VALUES = {
    "城市": ("北京", "上海", "广州", ..., "香港", "澳门"),
    "职级": ("实习生", "专员", "主管", "经理", "总监", ...),
    "口径": ("含税", "不含税", "税前", "税后", "按人天", "按月", ...),
}
```

> 可复用启示：**追问的触发面是一个产品决策，不是技术能力问题**。判得越宽，覆盖率越高但误伤越大。先定「绝不能误伤哪些问法」，再倒推阈值与白名单。

## 二、插入点必须在既有护栏之后，且逐条显式豁免

澄清判定不能一上来就判。它在编排图里的位置必须满足：

```
改写 → 检索 → V-01 内部组织问题判定 → 澄清判定 → 意图路由
                                      ↑ 只在这里
```

放在 V-01 之前，会把「公司年假怎么规定」这类内部组织问题抢走，破坏既有拒答口径；放在生成之后，答案已出，逻辑倒置。

同时必须**逐条显式豁免**，缺一条就是一个线上事故：

| 分支 | 为什么豁免 |
|---|---|
| `@mention` 指定文档 | 用户已明确限定范围，不该再问 |
| 附件提问 | 附件是确定的作答依据，检索库冲突无关 |
| 赛事比分 / 时效性问题 | 走 web 分支，知识库冲突不适用 |
| 指令型提问（「整理成表格」「总结一下」） | 是操作指令不是事实提问，反问无意义 |

```python
if not config.clarify_enabled or mentions or attachment_docs:
    return None
if strict_kb or is_internal_org_question(question):
    return None
if is_instruction_question(question):      # 指令型正则
    return None
```

指令型正则单独抽出来，别混在主语判定里：

```python
_INSTRUCTION_RE = re.compile(
    r"(整理成|整理为|汇总成|汇总为|总结一下|总结成|概括一下|列出|列成|"
    r"生成(?:一份|一个)?表格|做成表格|变成表格|翻译|改写成|润色|"
    r"写一份|起草|扩写|缩写|精简)"
)
```

## 三、坑：降级分支写了却没生效——blocking 模式下异常仍阻断

这是本轮真实踩到并修复的缺陷，值得单独记。

设计意图是「判定器异常/离线 → 降级为正常作答 + 末尾附注」。初版实现：

```python
try:
    detected = detect_clarify(...)
except Exception:
    detected = {"kind": "degraded", ...}      # 造了个降级结果

if not detected:
    return None
if config.offline or config.clarify_mode == "note":
    return {"clarify": detected}              # 附注分支
return {"route": "clarify", ...}              # ❌ 异常在 blocking 模式仍走到这里
```

问题：异常被兜住了，但 `degraded` 这个信息**没有参与后续分支判断**。在 `clarify_mode=blocking`（默认）下，异常路径照样返回 `route=clarify`，用户被一条空反问卡住，而正常答案永远不会产出——降级链路形同虚设。

**正解：用独立 `degraded` 标记，且在任何 mode 下都强制走附注分支**：

```python
degraded = False
try:
    detected = detect_clarify(...)
except Exception as e:
    logger.warning("追问判定异常，降级为正常作答 + 附注：%s", e)
    detected = {"kind": "degraded", "slot": "", "matched_slot": "", "values": [], "sources": []}
    degraded = True

if not detected:
    return None
# 降级优先级高于 mode，必须先判
if degraded or config.offline or config.clarify_mode == "note":
    return {"clarify": detected}
return {"route": CLARIFY_ROUTE, "context": [], "clarify": detected}
```

> 更普适的启示：**降级路径的判定必须排在业务分支之前**。「异常兜住了」≠「降级生效了」——兜底只是拿到一个默认值，还要证明这个默认值真的让主流程继续走下去。单测必须显式覆盖「blocking 模式下判定器抛错 → 仍产出答案 + 附注」，而不是只测 note 模式。

## 四、验收要「负例优先」：先证明不该问时不问

追问类功能的验收重点不是「该问时问了」，而是**「不该问时没问」**。误触发一次，用户就对系统失去信任；漏触发一次，只是少了一个优化点。

反例清单（每条都要有自动化断言）：

- 高分单一取值（D1/D2 类基线问题）→ 不反问，正常作答
- 域外问题（D5）→ 仍走 `refuse`，不被澄清抢走
- `@mention` / 附件提问 → 豁免
- 赛事比分 → 走 `web`
- 指令型提问（「整理成表格」）→ 不反问，照常执行
- 降级附注**只在触发时出现**，正常问句的答案末尾必须没有附注

正例只需一条：选中冲突样本 → `route=clarify`、`citations=[]`、`score=null`、只一条反问、审计 `route=clarify`。

## 五、双层证据：内存单测 + 独立演示库

判定逻辑用**内存级构造样本**单测（快、可离线、无外部依赖）；真实链路用**独立演示库**验证（证明 Chroma 过滤、KB 选中、SSE 全链路确实打通）。

演示库三条硬约束：

1. **独立 collection**，默认库与 FAQ 库片段数一律不动（改完要查一遍数字，写进报告）；
2. 演示文档放**测试资源目录**（如 `tests/fixtures/...`），不放 `data/` 生产目录；
3. 文档**首行与元数据/标题都必须显著标注「构造样本·非真实业务数据」**，任何汇报里写明这是构造数据。

```python
DEMO_KB_NAME = "演示库-FR013澄清（构造样本）"
DEMO_COLLECTION = "kb_clarify_demo"
# build() 建库并注册；cleanup() 可整体删除，不留残留
```

> 构造样本一定要**在标题和正文首行双重声明**。只写在文档内部某段，汇报截图时就会丢，容易被误当作真实业务数据引用。

## 六、配置项必须外置，不写死魔数

判定阈值、最小片段数、分层比例、槽位白名单、是否 LLM 润色，全部进 config：

```python
clarify_enabled: bool = True
clarify_mode: str = "blocking"           # blocking / note
clarify_min_score_ratio: float = 0.9
clarify_min_chunks: int = 2
clarify_tier_ratio: float = 0.9
clarify_slot_whitelist: str = "标准,额度,上限,目标,比例,期限"
clarify_llm_polish: bool = False         # 话术润色默认关
```

话术用纯模板（零延迟零 token），LLM 润色是可选增强且默认关闭——**追问发生在用户等待的最前端，多一次 LLM 调用就是多一段白等**。

## 七、审计口径：澄清≠拒答

| 场景 | `message_usage.route` | `qa_record.refused` |
|---|---|---|
| 正常作答 | `kb` / `web` / ... | 0 |
| 拒答 | `refuse` | 1 |
| **澄清** | `clarify` | **0** |

澄清轮 token 为空（不调模型），`citations=[]`。若把澄清记成 `refused=1`，论文里的拒答率会被系统性拉高，数据失真。注意 `qa_record` 表本身没有 `route` 列，路由只落在 `message_usage`。

## 验证方式（全离线可复现）

- 判定器纯函数 → 直接单测 `detect_clarify`，覆盖多值冲突 / 缺参数 / 指令型 / 无可比取值；
- 图级 → 假 embedding + 假模型跑通编排图，断言 `route ∈ {kb, refuse, clarify}` 与附注有无；
- 降级 → monkeypatch 判定器抛异常，断言 **blocking 模式下仍产出答案且带附注**；
- API 级 → TestClient 断言 `final.route=clarify`、`score=null`、`citations=[]`、`message_usage.route=clarify` 且 token 空；
- 真实链路 → 独立演示库（构造样本）走一遍 SSE，核对默认库片段数未变。

## 关联沉淀

- RAG 拒答与澄清分流判据设计（低分 → 澄清策略）—— 见本仓库同目录
- langchain-chroma 过滤参数 `filter` 非 `where` —— 见本仓库同目录
- langchain-chroma 预计算向量与真实库老 schema 坑 —— 见本仓库同目录
- 知识库未命中不联网的三重口径 —— 见本仓库同目录
