# LangGraph 流式输出与 CLI 自动化坑三则（stream messages 通道 / getpass 管道 / INSERT OR IGNORE 幂等）

> 沉淀时间：2026-10-20
> 项目：企业知识库 Agent（毕设，v0.4.6 用户认证与权限开发期）
> 版本：langgraph 1.x / langchain-core 1.x / Python 3.13 / Windows（PowerShell 5.1）

---

## 适用场景

- LangGraph `graph.stream(...)` 多通道流式输出，且图里存在**非生成节点内部的 LLM 调用**（查询改写、意图分类等）；
- CLI 程序用 `getpass` 隐式输入密码，又希望**脚本自动化**（管道喂参数 / 集成测试）；
- SQLite 用 `INSERT OR IGNORE` 实现「重复插入静默跳过」的幂等授权/绑定语义。

---

## 坑一：messages 通道会回放「非生成节点」的 LLM chunk，改写回显吞掉拒答文案

`graph.stream(input, config, stream_mode=["messages", "values"])` 的 messages 通道**不区分 chunk 来自哪个节点**。除了最终答案节点的 LLM token（AIMessageChunk），还会混进两类东西：

1. State 更新回放的 HumanMessage / AIMessage（多轮记忆写入）；
2. **rewrite_node 内部改写调用的 LLM chunk**（在线多轮时改写走真实 LLM，同样产出 AIMessageChunk）。

症状：多轮对话里问了改写能命中的问题，屏幕上先打出「改写后的问题」，然后真正的拒答/回答没了——因为打印循环把改写 chunk 当成了回答，`printed_stream` 已置 True，终态兜底 `if not printed_stream` 不再触发，**拒答文案被吞**。

解法：按流式元数据 `langgraph_node` 过滤节点来源，只放行真正的生成节点：

```python
for mode_key, payload in graph.stream(..., stream_mode=["messages", "values"]):
    if mode_key == "messages":
        chunk, meta = payload
        if (isinstance(chunk, AIMessageChunk) and chunk.content
                and meta.get("langgraph_node") != "rewrite_node"):   # ✅ 关键过滤
            print(chunk.content, end="", flush=True)
```

原则：**messages 通道 = 全图所有 LLM 调用的公共出口**，图里有几个 LLM 调用点就要过滤几个；`meta["langgraph_node"]` 是唯一可靠的来源标识。凡是「拒答分支不经模型、靠终态补打」的设计，都必须保证过滤条件与图的节点集合一致，否则拒答文案要么被吞要么重复。

---

## 坑二：getpass 有控制台就走 msvcrt 读键盘，管道喂不进，自动化挂起

Windows 上 `getpass.getpass()` 的行为分支：**检测到真实控制台（TTY）时走 `msvcrt.getwch()` 逐键读取**，根本不读 stdin。于是：

- 交互式运行：正常（键盘逐键读）；
- 管道/脚本喂入（`echo 密码 | python main.py ... --user x`）：**挂起等键盘**，自动化直接卡死。

解法：自动化测试里 monkeypatch 掉 getpass（pytest 生态内建支持）：

```python
def test_login(monkeypatch):
    monkeypatch.setattr("getpass.getpass", lambda *a, **k: "密码")  # 静态回填
    ...
```

原则：**getpass 只为「人机交互」设计，不要指望它参与任何自动化链路**。CLI 同时要支持交互与自动化时，可以加一个环境变量/参数旁路（如 `KB_PASSWORD`），或测试/脚本统一 monkeypatch。本项目选择 pytest monkeypatch + 不给 CLI 加明文密码旁路（安全优先）。

---

## 坑三：INSERT OR IGNORE 的幂等完全依赖唯一约束，没建索引就是静默重复堆积

以为 `INSERT OR IGNORE INTO doc_visibility(source, role) VALUES(?, ?)` 天然幂等（重复授权自动跳过）——**错**。`OR IGNORE` 只在触发唯一约束（或主键/NOT NULL 冲突）时跳过：

- 表上若没有 `(source, role)` 唯一索引 → 每次插入都成功，**重复行无限堆积**，且 `cursor.rowcount` 恒为 1，「靠 rowcount 判断是否已存在」的校验全部失真（本项目授权命令打印「新增」还是「已存在」依赖它）；
- 建了唯一索引 `CREATE UNIQUE INDEX idx_vis_uniq ON doc_visibility(source, role)` → 重复插入命中约束被 IGNORE，rowcount 为 0，幂等语义成立。

```sql
-- 先建唯一索引，INSERT OR IGNORE 才有幂等语义
CREATE UNIQUE INDEX IF NOT EXISTS idx_vis_uniq ON doc_visibility(source, role);
```

排查姿势：发现「明明该幂等的表越插越多」时，直接查表 DDL / `PRAGMA index_list(表名)` 确认唯一约束是否存在，不要先怀疑代码逻辑。同理适用于 `INSERT OR REPLACE`（没有唯一键它会变成纯 INSERT）、`ON CONFLICT ... DO NOTHING`（同样依赖冲突目标）。

---

## 验证方式

- 坑一：离线 chat 走拒答分支 + 在线多轮改写场景双实测（v0.4.6 实跑发现并修复）；
- 坑二：pytest monkeypatch getpass 后 24 项认证用例全绿（tests/test_auth.py）；
- 坑三：授权两次同一 (source, role)，第二次应报「已存在」且表内仅 1 行（CLI 实跑 + DB 直查双验证）。

## 关联沉淀

- LangGraph 节点 config 注入坑 —— 见本仓库同目录
- MCP 工具调用三坑（async with / async-only / content blocks）—— 见本仓库同目录
