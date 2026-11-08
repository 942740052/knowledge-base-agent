# LangChain 1.x 迁移坑（langchain-migration）

> 创建日期：2026-10-19
> 最后更新：2026-10-19
> 关联模块：AI 应用开发 / 企业知识库 Agent（毕设 A）
> 适用版本：langchain 1.4.6 / langchain-chroma 1.x / langgraph 1.x（2026-10 的当前版本）

---

## 一、背景

按网上教程（多基于 langchain 0.1/0.2 时代）写代码，装最新 langchain 1.x 后接连爆坑。教程与包文档的版本错位是 AI 应用开发的最大时间黑洞之一。

---

## 二、包名与模块路径变化

| 教程写法（旧） | 1.x 实际写法 | 说明 |
|---|---|---|
| `from langchain_textsplitters import ...` | `from langchain_text_splitters import ...` | 包名多下划线，ImportError 但提示模糊 |
| `langchain_community.document_loaders` | 同名可用 | 但有 DeprecationWarning，功能正常 |
| `Chroma.count()` | `collection._collection.count()` | 顶层 count 方法被移除，走底层 chromadb 接口 |
| `chromadb.Client.delete_collection` | `Chroma(...).delete_collection()` | langchain-chroma 1.x 提供顶层删除方法 |

**排查手段**：`python -c "import xxx; print([m for m in dir(xxx) if 'count' in m.lower()])"` 快速探查可用 API；报 ImportError 时先 `pip show` 确认包名拼写。

---

## 三、LangGraph 流式输出坑（messages 模式）

`graph.stream(..., stream_mode=["messages", "values"])` 的 messages 通道**不只回传 LLM token**：state 更新的 HumanMessage / AIMessage 也会被回放（多轮记忆写入时），不做过滤会导致**答案重复输出两遍**。

正确过滤：只处理 `AIMessageChunk`（token 增量），跳过完整 Message（state 回放）：

```python
from langchain_core.messages import AIMessageChunk

for mode, payload in graph.stream(inputs, cfg, stream_mode=["messages", "values"]):
    if mode == "messages":
        chunk, meta = payload
        if isinstance(chunk, AIMessageChunk) and chunk.content:
            print(chunk.content, end="")   # 只打真 token
    else:
        final_state = payload               # values 通道拿终态
```

另一个坑：**不经 LLM 的节点（如固定文案拒答节点）没有流式 chunk**，前端要有「无流式输出时从终态 answer 补打」的兜底，否则拒答文案不显示。

---

## 四、SqliteSaver 会话持久化（正确姿势）

```python
from langgraph.checkpoint.sqlite import SqliteSaver
import sqlite3
checkpointer = SqliteSaver(sqlite3.connect(db_path, check_same_thread=False))
graph = builder.compile(checkpointer=checkpointer)
graph.invoke({"question": q}, {"configurable": {"thread_id": tid}})
```

要点：
1. `check_same_thread=False` 必须加（SQLite 默认禁止跨线程）。
2. thread_id 放 `configurable`，跨进程/重启用同 thread_id 即可恢复完整历史（实测 4 轮历史新进程全量恢复）。
3. `add_messages` reducer 让 state.messages 自动增量累积，多轮历史无需手工拼。

---

## 五、自定义假模型（离线自检）实现要点

继承 `BaseChatModel` 最小实现三件套：

```python
class OfflineChatModel(BaseChatModel):
    @property
    def _llm_type(self) -> str: ...
    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult: ...
    def _stream(self, messages, stop=None, run_manager=None, **kwargs): yield ChatGenerationChunk(...)
```

坑：**正则匹配提示词标记时注意全角/半角**。提示词写「【参考资料】」（全角），假模型正则却匹配 `\[参考资料\]`（半角）→ 永远匹配不上，静默降级到闲聊模板，极难发现。中文系统里正则统一用全角括号测试。

---

## 六、PowerShell 内联 python 的炸点

`python -c "..."` 在 PowerShell 5 里：
- 多层括号 `[[] for ...]` 会被解析器误拆（引号内转义不可靠）
- 双引号字符串内的 `$`、反引号是 PS 语法字符

**铁律：超过一行的 python 逻辑直接写临时 .py 文件执行，别内联。**（VS Code 场景下尤其如此）

---

## 七、关联资源

- 项目：企业知识库 Agent（`d:\学习\企业知识库Agent-knowledge-base-agent\src`，全部坑位的复现代码）
- 相关经验：同目录《RAG检索质量调优-rag-retrieval-tuning.md》

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-10-19 | 初始创建：text_splitters 包名、Chroma API 变化、messages 流回放坑、SqliteSaver 姿势、全角半角正则坑（源自 v0.3.0 开发） |
