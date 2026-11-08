# LangGraph 会话分叉「图输入播种」与 E2E 中文编码坑（三则）

> 来源：企业知识库Agent v1.10.0（复刻 WeKnora 三期：会话分叉 / 用量统计 / 标题自动生成）开发实战，2026-10-25
> 关联：`LangGraph节点config注入坑` / `LangGraph流式输出与CLI自动化坑三则`

## 坑一：SqliteSaver 检查点无法跨 thread 复制 → 分叉会话用「图输入播种」

**需求**：把一个会话的前 N 轮问答复制成新会话（WeKnora 的 session_fork），且新会话续聊要有上下文。

**死路**：LangGraph checkpoints 与 `thread_id` 绑定，**没有跨 thread 复制接口**。想在新 thread 预写检查点只能 `graph.update_state(config, values, as_node=…)`——空 thread 上 `as_node` 语义微妙（写 `__start__` 后续聊可能从中间恢复、不跑 START），风险高。

**正解**：State 的 `messages` 通道用了 `add_messages` reducer 时，**图输入直接带 `messages` 键**就等价「首轮前注入历史」：

```python
# stream_answer 内
graph_input = {"question": q}
if seed_messages:
    graph_input["messages"] = list(seed_messages)   # add_messages 会追加进通道
graph.stream(graph_input, cfg, stream_mode=[...])
```

实证：播种 2 条 → 首轮检查点 4 条（seed + 当轮 QA）→ 次轮**不带 seed** 仍 6 条（检查点已持久化）。比 update_state 干净一个数量级。

**配套机制（自愈式检测）**：不依赖 fork 时的进程内存态——chat 链路每次检测「`graph.get_state(...).values.get("messages")` 为空 **且** `count_turns(tid) > 0`」→ 判定为分叉会话（或检查点丢失的历史会话）→ 从 `qa_record` 重推导 QA 对播种。服务重启语义不丢失，还顺手覆盖「检查点丢失」场景。检测可靠的依据：**所有作答节点（含 refuse）都写 messages**，正常轮次后检查点必非空。

## 坑二：Git Bash curl 发中文 JSON body → FastAPI「There was an error parsing the body」

Windows Git Bash 里 `curl -d '{"question":"公司年假有几天？"}'`，shell 按 **GBK** 编码字节传出，FastAPI 按 UTF-8 解析 JSON 直接 400（`{"detail":"There was an error parsing the body"}`），且报错不指明编码问题，极难定位。

**正解**（两选一）：
1. UTF-8 文件中转：Python 写请求体文件（`json.dumps(..., ensure_ascii=False)` 写 UTF-8），`curl --data-binary @body.json`；
2. E2E 直接用 Python `requests`（`json=` 参数天然 UTF-8），别经过 shell。

（与项目 AGENTS.md「PowerShell 中文管道编码」同族坑：**Windows shell 传中文一律文件中转或绕开 shell**。）

## 坑三：流式 token 用量采集——上游只报部分字段，宁 NULL 勿伪造

- 流式模式下 token 用量藏在 `AIMessageChunk.usage_metadata`（通常**末块**才有，累积值取「后写覆盖」即可）；
- **部分 OpenAI 兼容实现（实测 DeepSeek）只可靠上报 `total_tokens`**（prompt/completion 为 0）——落库保留原值，聚合时用 `with_tokens` 单列区分「有统计的轮次」，**不要把 NULL/0 混为一谈**（观测数据宁可缺数不可造假）；
- 采集/落库全程 try/except 只 WARN：用量是观测旁路，不能影响已产出的回答。

## 附：REA MCP 30 秒客户端时限 → CLI 回退的正确姿势

REA MCP 工具在客户端有 ~30s 硬时限，`analyze_javascript_application` 这类分钟级分析会超时中断（Evidence 显示 `Source analysis was interrupted`，0 文件解析完成）。正确回退：

```bash
# 1) 改 CLI（无 MCP 时限）+ 2) 提高每源时限 + 3) 只选入口 chunk（别全量 83 个文件）
npx -y rea-agents@6.8.0 analyze-javascript-application <path> \
  --source-path "assets/main-xxx.js" \
  --analysis-timeout-ms 600000 \
  --detail summary --evidence_output out.json \
  --view '{"kind":"javascript-routes","collection":"routes"}'
```

注意 `--view` 必须带 `collection`（报错会列出合法值）；CLI 默认输出 **YAML**（要 JSON 加 `--format json`）。超限文件（如 264MB Go 单体 > 256MB 上限）不会硬啃，显式拒绝。
