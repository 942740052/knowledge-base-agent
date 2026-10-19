# 企业知识库 Agent（毕业设计）

> 论文题目：基于大语言模型的企业知识库智能问答系统设计与实现
> 项目性质：毕业设计（论文 + 系统双重交付）
> 独立仓库：Gitee 单独维护
> 当前阶段：第一阶段「选题与框架搭建」（10.19 – 10.26）

---

## 一、项目简介

一个基于 **大语言模型（LLM）+ 检索增强生成（RAG）+ Agent 编排** 的企业知识库智能问答系统：用户上传文档后，通过自然语言提问，系统检索知识库中最相关内容，结合大模型生成**带出处、可溯源**的准确回答；对于知识库未覆盖的问题，系统**主动拒答**而非编造，从而缓解大模型幻觉。

## 二、核心能力（四大模块）

| 模块 | 职责 | 关键技术 |
|------|------|---------|
| 文档处理 | 加载、切分、向量化、幂等入库 | TextLoader / RecursiveCharacterTextSplitter / bge-m3 |
| 检索增强 | 语义检索、拒答判定 | Chroma / similarity_search_with_score |
| 智能问答 | 提示词构建、带引用流式生成 | ChatOpenAI / StrOutputParser / stream |
| Agent 编排 | 意图分类路由、多轮记忆、工具集成 | LangGraph / checkpointer / MCP |

## 三、技术栈

- **对话模型**：DeepSeek（deepseek-chat）
- **向量模型**：硅基流动 BAAI/bge-m3（1024 维）
- **向量数据库**：Chroma（嵌入式）
- **编排框架**：LangChain + LangGraph
- **工具协议**：MCP（Model Context Protocol）
- **语言**：Python 3.11+

## 四、目录结构

```
企业知识库Agent-knowledge-base-agent/
├── README.md                        # 本文件
├── .gitignore
├── requirements.txt                 # 依赖清单
├── docs/
│   ├── 论文-thesis/                 # 毕设论文（三层提纲/开题/任务书/正文）
│   ├── 设计-design/                 # 企业级设计文档（9 份说明书 + 功能清单）
│   │   ├── 功能清单-functional-list.xlsx   # ★功能确认表（写需求文档前先定）
│   │   ├── 需求规格说明书-srs.md
│   │   ├── 功能规格说明书-functional-spec.md
│   │   ├── 系统架构说明书-architecture.md
│   │   ├── 概要设计说明书-hld.md
│   │   ├── 详细设计说明书-lld.md
│   │   ├── 数据库设计说明书-database.md
│   │   ├── 接口设计说明书-api.md
│   │   ├── 测试计划说明书-test-plan.md
│   │   └── 测试用例说明书-test-cases.md
│   └── 计划-plan/                   # 项目管理（长期计划/周期/TodoList）
├── src/                             # 源代码（后续开发）
├── data/                            # 知识库素材
└── tests/                           # 测试
```

## 五、运行方式

> 待「第二阶段：代码框架搭建」完成后填写。当前阶段仅完成框架与文档，不编写业务代码。

---

## 六、进度

详见 [长期计划](docs/计划-plan/长期计划-long-plan.md)、[毕设周期](docs/计划-plan/毕设周期-schedule.md)、[TodoList](docs/计划-plan/TodoList.md)。
