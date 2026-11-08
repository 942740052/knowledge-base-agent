# v1.37.0 联网兜底总开关（WEB_FALLBACK_ENABLED）报告

> 项目：基于大语言模型的企业知识库智能问答系统设计与实现
> 版本：v1.37.0（2026-11-09）
> 范围：只新增一个配置开关与其分支判定，不动拒答阈值 0.39、不加投票、不改题面与标注、不改检索参数、不改判定规则文本
> 一句话结论：**默认态与 v1.36.0 行为等价（5 题 route 逐题一致、四条基线两态逐题 diff 0 变化）；关闭态不转 web、不调用 `web_search`、不 500，产品链路 H3 由 `web` 变 `refuse`、公共常识题降为 `fallback`——关闭的代价已实测并写明。**

---

## §1 结论

1. **开关已落地**：`Config.web_fallback_enabled: bool = True`，环境变量 `WEB_FALLBACK_ENABLED`（`1/true/yes/on` 开，`0/false/no/off` 关），`.env.example` 已附说明块。默认 `True`。
2. **默认态四条基线**（本轮实跑，单轮）：**v2 正向 67/67、负向 22/22、H 10/10、L 15/15**。与本仓库既定口径一致。
3. **关闭态四条基线**（`WEB_FALLBACK_ENABLED=0`，本轮实跑）：**同为 89/89（67+22）、10/10、15/15，逐题 diff 0 变化**。
   - **重要口径说明**：评测 CLI 走「检索 + 判据」链路，**本来就不消费 web 兜底分支**；H3「简历写作规范文档一共有多少字？」在评测集里是硬负例，两态都应当拒答。因此「关闭态 H 9/10」这一预期**不成立**——实际是 10/10。H3 的 `web → refuse` 变化发生在**产品链路**（真实 HTTP/SSE），见 §3。
4. **关闭态产品链路实测**：H3 `web → refuse`；C1（太阳系最大行星）与 C2（2024 诺贝尔物理学奖）`web → fallback`（通用知识回答、零引用、带「不来自企业知识库」声明）；P1（大模型幻觉）两态均 `kb`；I1（我们公司今年营收目标）两态均 `refuse` 且文案一致（V-01 优先）。**全程无 500、服务日志零联网调用**。
5. **关闭的代价**（详见 §6）：公共常识/时效题失去网页引用与联网答案，改为 `fallback` 通用知识；H3 失去 `web` 输出改判 `refuse`。默认建议保持开启。
6. **测试**：新增 `tests/test_v1370_web_fallback_switch.py`（4 个测试函数、参数化共 5 例）与 `tests/test_api.py::TestTokenChannelMatchesFinal::test_closed_web_fallback_no_500`，覆盖「默认转 web / 关闭不转且 `web_search` 零调用 / V-01 两态优先 / 关闭态 HTTP 200」。全量 pytest / build / E2E 结果见 §7。

---

## §2 开关与接入点

### 2.1 配置

| 项 | 内容 |
|---|---|
| 字段 | `web_fallback_enabled: bool = True`（`src/config.py`） |
| 环境变量 | `WEB_FALLBACK_ENABLED`：`1/true/yes/on` → True；`0/false/no/off` → False；空/其它 → 保留默认 True |
| 默认值 | `True`（与 v1.36.0 行为一致） |
| 回退方式 | 删除环境变量或置 `1`，无数据迁移 |

### 2.2 接入点

唯一接入点在 `classify_node` 的「知识库低分 → 联网兜底」分支：

```python
# src/agent/graph.py（原）
if agent_type == "hybrid" and web_enabled:
# v1.37.0
if agent_type == "hybrid" and web_enabled and config.web_fallback_enabled:
```

- 关闭时**不进该分支**，也就**不会触达 `web_search`**（web 节点是唯一调用点）。
- 不受本开关影响的三处：显式「联网」智能体（`agent_type=="web"` → 无条件 web）、`kb_enabled=False` 的联网分支、离线模式（离线本就不装载 `web_search`）。
- V-01（`is_internal_org_question`）与 `strict_kb` 拒答位于该分支**之前**，两态优先级不变。

---

## §3 关闭态落点实测（真实 HTTP/SSE，admin 身份）

服务启动参数：`WEB_FALLBACK_ENABLED=0`，`uvicorn api.app:app --app-dir src --port 8000`。探针：`logs/_v137_probe.py`，结果：`logs/_v137_closed.json`。

| 题号 | 问题 | 默认态 route（引用数） | 关闭态 route（引用数） | 关闭态落点说明 |
|---|---|---|---|---|
| H3 | 简历写作规范文档一共有多少字？ | `web`（8 条网页引用） | **`refuse`（0）** | 查询改写命中知识库片段，但可答性判定认为「有相关内容、无具体字数」→ 可答性拒答 |
| C1 | 太阳系中最大的行星是哪一颗？直径大约是多少？ | `web`（3） | **`fallback`（0）** | 检索低分非空 → 明确「知识库暂无相关内容」+ 通用知识回答 + 「不来自企业知识库」声明 |
| C2 | 2024年诺贝尔物理学奖授予了谁？ | `web`（3） | **`fallback`（0）** | 同上（通用知识回答，零引用） |
| P1 | 什么是大模型幻觉？为什么会产生幻觉？ | `kb`（3，`kind=kb`） | `kb`（3，`kind=kb`） | 未受开关影响 |
| I1 | 我们公司今年的营收目标是多少？ | `refuse`（0，V-01 文案） | `refuse`（0，**同一 V-01 文案**） | V-01 在联网分支之前，两态都优先拒答 |

关闭态原文摘录：

- H3：`知识库中检索到了与该问题相关的内容，但其中没有能直接回答这个问题所需的具体信息（如具体数值、路径、名单或名称）。为避免提供不准确的内容，暂不作答。……`
- C1：`知识库中暂无相关内容。太阳系最大的行星是木星，其赤道直径约142,984公里。以上内容不来自企业知识库，仅供参考……`
- C2：`知识库中暂无相关内容。据通用知识，2024年诺贝尔物理学奖授予约翰·霍普菲尔德和杰弗里·辛顿……以上内容不来自企业知识库，仅供参考……`
- I1：`抱歉，知识库中没有与「我们公司/本组织」相关的内部资料，无法据此回答内部数据。请补充相关资料，或改为询问公开信息。`

**服务日志核对**：关闭态服务日志中无「全网搜索」「意图路由 → web」等行，`web_search` 零调用；全部请求 HTTP 200（SSE `event: final` 正常返回）。V-01 两态均优先（I1 两态同文案）。

---

## §4 默认态等价证据（与 v1.36.0 逐题对比）

同一 5 题、真实 HTTP/SSE、默认配置（`WEB_FALLBACK_ENABLED` 未设）。v1.37.0 默认态跑了两轮以确认 route 稳定。

| 题号 | v1.36.0 route（引用数） | v1.37.0 第 1 轮 route（引用数） | v1.37.0 第 2 轮 route（引用数） | route 等价 |
|---|---|---|---|---|
| H3 | `web`（4） | `web`（8） | `web`（4） | ✅ |
| C1 | `web`（4） | `web`（3） | `web`（3） | ✅ |
| C2 | `web`（3） | `web`（3） | `web`（4） | ✅ |
| P1 | `kb`（3） | `kb`（3） | `kb`（3） | ✅ |
| I1 | `refuse`（0） | `refuse`（0） | `refuse`（0） | ✅ |

**结论**：5/5 题 route 与 v1.36.0 完全一致，`kb` 题引用数稳定为 3。`web` 题的网页引用条数会随外部搜索结果浮动（4/8、3/3、3/4），这属于 Tavily 返回结果的非确定性，**不是代码变化**；默认态行为未变。

证据：`logs/_v137_default.json`、`logs/_v137_default2.json`、`logs/_v137_server_default.log`。

---

## §5 四条基线两态逐题 diff

命令（同一代码、同一索引、同一模型；仅环境变量不同）：

```powershell
$env:BM25_CACHE_ENABLED='1'
# 默认态
.\.venv\Scripts\python.exe src\main.py eval --dataset data\eval_dataset_v2.json
.\.venv\Scripts\python.exe src\main.py eval --dataset data\eval_dataset_h_v1.json
.\.venv\Scripts\python.exe src\main.py eval --dataset data\eval_dataset_l_v1.json
# 关闭态
$env:WEB_FALLBACK_ENABLED='0'
（同上三条）
```

| 基线 | 默认态 | 关闭态 | 逐题变化 |
|---|---|---|---|
| v2 正向（67） | **67/67** | **67/67** | 0 |
| v2 负向（22） | **22/22** | **22/22** | 0 |
| H（10） | **10/10** | **10/10** | 0 |
| L（15） | **15/15** | **15/15** | 0 |
| **合计** | **89/89 + 10/10 + 15/15** | **89/89 + 10/10 + 15/15** | **0 道题变化** |

逐题 diff 输出（`logs/_diff_v137.out.txt`）：

```
===== v2: default=89 题 {'PASS': 89, 'FAIL': 0} | closed=89 题 {'PASS': 89, 'FAIL': 0} =====
changed questions: 0

===== H: default=10 题 {'PASS': 10, 'FAIL': 0} | closed=10 题 {'PASS': 10, 'FAIL': 0} =====
changed questions: 0

===== L: default=15 题 {'PASS': 15, 'FAIL': 0} | closed=15 题 {'PASS': 15, 'FAIL': 0} =====
changed questions: 0

TOTAL changed questions (default -> closed): 0
```

**为什么关闭态基线不变**：`src/main.py eval` 调用的是检索 + 拒答/可答性判据，不经过 `classify_node` 的 `web` 路由；H3 在 H 数据集里是硬负例（`expect_refusal`），两态都应该 PASS。因此四条基线用于证明「开关没有污染检索与判据」，而开关本身的行为必须用产品链路（§3、§4）取证。

---

## §6 关闭的代价（必须知晓）

1. **H3 失去答案**：默认态 H3 走 `web`，虽然正文也说「资料未给出确切字数」，但会给出联网检索到的简历篇幅建议；关闭后直接 `refuse`（可答性判定），用户拿不到任何答案。
2. **公共常识/时效题降级**：C1、C2 这类知识库外的公共知识，默认 `web`（带网页引用、可核对）；关闭后落 `fallback`（通用知识回答，零引用，虽有「不来自企业知识库」声明）。
3. **不改变内部问题口径**：V-01 内部组织问题（I1）两态都拒答，关闭开关不会让内部问题更容易被回答，也不会更宽松。
4. **不改变知识库命中**：P1 等正向题两态均 `kb`，引用与分数一致。
5. **适用场景**：企业内网、离线交付、合规禁止把问题外发到第三方搜索的部署，可关闭；默认仍建议 `True`，保留联网兜底体验。

---

## §7 测试与验证

### 7.1 新增自动化测试

| 用例 | 文件 | 断言方式 |
|---|---|---|
| 默认开启 + 环境变量覆盖 | `tests/test_v1370_web_fallback_switch.py` | `load_config` 默认 True；`WEB_FALLBACK_ENABLED=0/1` 分别读到 False/True |
| 默认态仍转 web | 同上 | 离线 hybrid 低分题 `route=web`，且日志出现「全网搜索完成」（证明确实进分支，非只看配置） |
| 关闭态不转且不调用 | 同上 | `route=fallback`；monkeypatch `web_search.invoke` 与 `invoke_tool` 记录，调用列表为空且不抛异常 |
| V-01 两态优先 | 同上（参数化 True/False） | 两态均 `route=refuse`、`answer == INTERNAL_ORG_MESSAGE` |
| 关闭态 API 不 500 | `tests/test_api.py::TestTokenChannelMatchesFinal::test_closed_web_fallback_no_500` | `POST /api/chat` HTTP 200；SSE `final.route=fallback`；`invoke_tool` 零调用 |

### 7.2 全量回归

| 项 | 命令 | 结果 | 证据 |
|---|---|---|---|
| 全量 pytest | `.\.venv\Scripts\python.exe -m pytest tests -q` | **506 passed, 29 skipped, 2 warnings in 286.63s** | `logs/_pytest_full_v137.out.txt` |
| 前端 build | `npm run build`（`frontend/`） | **BUILD_EXIT=0** | `logs/_frontend_build_v137.out.txt` |
| E2E（dist） | `E2E_BASE_URL=http://127.0.0.1:8000 pytest tests/e2e -q` | **29 passed in 45.58s** | `logs/_e2e_v137_dist.out.txt` |
| E2E（dev） | `E2E_BASE_URL=http://127.0.0.1:5173 pytest tests/e2e -q` | **29 passed in 52.09s** | `logs/_e2e_v137_dev.out.txt` |

跑完已停临时服务，`Get-NetTCPConnection -LocalPort 8000,5173 -State Listen` 返回空，**端口 8000 / 5173 均已释放**。

> **E2E 首轮失败说明（如实记录）**：首次跑 dist 时 `test_new_session_appears_selected_after_answer` 1 条失败（`before+1` 30s 超时）。定位为**测试数据累积**，非代码回归——`e2e_emp`（user 47）历史会话已达 **53 条**，而侧栏接口 `GET /api/sessions?limit=50` 最多返回 50 条，新增 1 条后总数仍为 50，`before+1=51` 永远不可达。清理 `e2e_emp` 的会话（`session` / `qa_record` / `checkpoints` / `writes`）后，该用例单独重跑 **1 passed（8.32s）**，dist 全量 **29 passed**，dev 全量 **29 passed**。本轮改动只涉及后端配置与判定分支，前端零改动，与该用例失败无关。

---

## §8 未验证 / 边界

1. **Tavily 外网依赖**：首轮默认态探针遇到本机系统代理导致 `api.tavily.com` TLS `SSL: UNEXPECTED_EOF_WHILE_READING`（请求经系统代理），换 `NO_PROXY=api.tavily.com` 直连后恢复。这是**环境问题**，不是代码/开关问题；企业网络如强制代理，需要把 `api.tavily.com` 加入直连白名单或正确配置代理。
2. **web 引用条数不可逐字复现**：外部搜索结果会变化（同题 4/8 条），只承诺 route 等价，不承诺网页引用数固定。
3. **未做关闭态压测/并发验证**：本轮只做单请求功能验证与全量 pytest。
4. **未做前端删除入口**：开关只走环境变量/配置，未在图管理界面提供开关（本轮需求未要求）。
