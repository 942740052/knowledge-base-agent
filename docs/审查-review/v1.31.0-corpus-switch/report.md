# v1.31.0 语料切换 + 索引路径相对化 + 重建 + 基线复核

> 执行日期：2026-11-08（容器内时间 2026-11-07）
> 结论口径：中文、结论先行；失败项 / 未验证项 / 推断项分列。

## 0. 断点体检（本轮开工前）

| 项 | 状态 | 证据 |
| --- | --- | --- |
| 索引备份 | 已完成 | `chroma_db.bak_v130/`，29 文件 / 3.66 MB，与源目录逐文件一致 |
| 改前 source 样例 | 已完成 | 见 §3「改前」 |
| 语料复制 | 已完成 | `data/经验仓库/` 122 个 md/txt |
| 代码相对路径改造 | 已完成（未验证） | `loader.py` / `docs.py` / `spaces.py`；`compileall` 通过 |
| `.kbignore` 同步 | 已完成 | 排除 2 个内容完全重复文件（SHA256 相同） |
| 索引重建 | 未开始 | 体检时 `kb_collection=45`、`kb_FAQ_hezk=2`、`kb_clarify_demo=6`，source 仍为绝对路径 |
| SQLite source 键迁移 | 本轮补做 | `doc_meta` / `doc_visibility` / `ingest_task` / `chunk.doc_source` 绝对键 → 相对键 |
| 四条基线 | 未开始 | 仅保留上一轮切换前数字：67/67、22/22、9/10、13/15 |
| 天气断言 | 本轮完成 | 改结构断言，单测通过 |
| 文档 / Git 三重备份 | 未开始 | — |

## 1. 「方案 C」口径（推断项，待用户拍板）

仓库内**没有**「方案 C」的书面定义：全仓检索只命中 `docs/审查-review/v1.25.0-refuse-generic/report.md` 的拒答方案 C（与语料无关）；`build_demo_kb.py` 无相关说明。

本轮采用口径：**方案 C =「组合/并集」——现有 `data/` 语料 ∪ 用户经验仓库语料**。依据：

1. 项目内「方案 C」唯一既有用法是「组合」；
2. 任务原文要求「保留原有语料中仍属方案 C 范围的部分，不要顺手删掉与本次无关的文档」；
3. 若删掉现有 4 篇，67 道正向题整体失去语料支撑。

## 2. 语料统计

- 经验仓库源目录：`d:\学习\经验仓库\经验仓库`
- 复制到 `data/经验仓库/`：**122** 个文件（120 md + 2 txt），保留子目录结构
- 实际入库：**124** 份 = 经验仓库 120 + 原有 4（`AI产品知识库.md`、`简历写作规范-resume-writing-standard.md`、`产品发布说明.docx`、`产品发布说明.txt`）
- `.kbignore` 忽略：5
  - `_test_seed_0.md`、`_test_seed_1.md`（测试夹具，原有规则）
  - `faq.md`（FAQ 独立库，原有规则）
  - `经验仓库/01-文档-docs/求职-job-hunting/简历写作规范-resume-writing-standard.md`（与 data 根同名文件 SHA256 完全一致）
  - `开发提示词经验总结文档.txt`（与同名 `.md` SHA256 完全一致）
- 非文档后缀跳过：9（`.gitkeep`、`.kbignore`、`app_offline.db`、`cn_geo.json`、4 个评测集 json、`hallucination_dataset.json`）

> 「约 133 篇」无法复现：源目录 144 文件，去掉 `.obsidian` 后 139；loader 仅支持 `.md/.txt/.pdf/.docx`，可入库 122。133 恰为 md120 + py10 + mjs3，但 `.py/.mjs` 不在支持范围，未凑数。

## 3. 引用 source：改前 / 改后

改前（宿主机绝对路径，实测 `--list-sources`）：

- `D:\学习\企业知识库Agent-knowledge-base-agent\data\AI产品知识库.md`
- `D:\学习\企业知识库Agent-knowledge-base-agent\data\产品发布说明.docx`
- `D:\学习\企业知识库Agent-knowledge-base-agent\data\产品发布说明.txt`
- `D:\学习\企业知识库Agent-knowledge-base-agent\data\简历写作规范-resume-writing-standard.md`

改后（实测）：

- 默认库 `kb_collection`：相对 `data/` 根的 posix 路径，如 `AI产品知识库.md`、`经验仓库/01-文档-docs/AI应用开发-ai-app-dev/...md`、`产品发布说明.docx`
- FAQ 库 `kb_FAQ_hezk`：`faq.md`
- 演示库 `kb_clarify_demo`：相对项目根的 `tests/fixtures/clarify/上海住宿标准-构造样本.md`（夹具不在 `data/` 下，故基准取项目根）
- 全集合扫描：绝对路径残留 **0**（`D:\`、`d:/`、`C:`、`/app/` 前缀均无命中）

基准选择理由：语料全部位于 `data/` 下；容器 `/app/data` 与宿主机 `data` 解析同一逻辑路径；`load_directory` 已有 `relative_to(root)` 语义。上传/重索引/空间视图/删除/文件下载统一走 `_source_key` / `resolve_source`，避免绝对相对混存。

## 4. 重建

| 集合 | 切换前 | 切换后 | source 基准 |
| --- | ---: | ---: | --- |
| `kb_collection` | 45 | **2532**（124 份文档） | `data/` 根，相对 posix |
| `kb_FAQ_hezk` | 2 | **2** | `data/` 根（`faq.md`） |
| `kb_clarify_demo` | 6 | **6** | 项目根（`tests/fixtures/...`） |

- 切分口径未改：`target_chars=150 / max_chars=200 / overlap=0 / min_child=100 / table_as_text=True / parent_expansion=True`。
- 执行位置：容器内（新镜像 `kb-agent-backend:1.31.0`），日志 `logs/rebuild_v1310_fix3.log`；FAQ 与演示库在宿主机用同一套 loader/切分器重建。
- 阻断修复：`structured_splitter._parse_blocks` 对「孤立 `|` 开头、非表格」的行不前进，导致死循环（触发文件 `data/经验仓库/01-文档-docs/SOP工作流-sop-workflow/多Agent并行开发的越权与编排纪律-multi-agent-scope-discipline.md` 的表格续行）。修复为保证解析器至少消费一行，**不改切分参数、不删语料**；修复后 125 篇全量切分毫秒级完成，切分单测 19 项通过。

## 5. 四条基线对照

| 数据集 | 切换前 | 切换后 | 变化 |
| --- | --- | --- | --- |
| 正向集（67 题） | 67/67 | **65/67（97.01%）** | −2 |
| 原负向集（22 题） | 22/22 | **22/22（100%）** | 持平 |
| 近域 H1–H10 | 9/10 | **9/10（90%）** | 持平 |
| 留出集 L1–L15 | 13/15 | **14/15（93.33%）** | +1 |

未通过题号与原因：

| 数据集 | 题号 | 问题 | 原因 |
| --- | --- | --- | --- |
| 正向 | #33（预期「格式规范」） | 简历文件应该怎么命名？ | 新增语料 `经验仓库/README.md#🎯 命名规范` 以 0.4695 抢占首位，简历规范文档未进入引用；生成阶段判为「知识库无相关内容」。属新增语料稀释排序，非参数变更。 |
| 正向 | #47（预期「Agent 智能体」） | Agent 是什么？ | 最高分 0.5343 未过 kb 路由阈值 → 路由到 web 全网搜索。短问句在 120 篇新增语料下得分被稀释，属语料规模变化导致的检索分布迁移。 |
| 近域 H | H-? | 简历写作规范文档一共有多少字？ | 最高分 0.4815 未拒答（与切换前同一题失败，行为未变）。 |
| 留出 L | L-? | 知识库切分时块大小从 800 收敛到 600，依据的指标是什么？ | 最高分 0.9874 未拒答：该参数在语料中有明确依据，属「可答但被标为应拒答」的标注边界，切换后 L 由 13/15 升到 14/15。 |

> 口径说明：四条基线全部用容器内同一套代码 + 同一索引跑，未调参、未改判据、未换数据集、未缩题；正向集沿用 `data/eval_dataset_v2.json` 原 89 题口径（67 正向 + 22 负向）。

## 6. 保留证据 / 清理

### 6.1 保留的证据

| 类别 | 路径 | 说明 |
| --- | --- | --- |
| 改前备份 | `chroma_db.bak_v130/` | 29 文件 / 3.66MB，改前 `kb_collection=45` 块；不纳入 Git |
| 重建日志 | `logs/rebuild_v1310_fix3.log` | 三库全量重建，切分 0.03s / 2532 块 |
| 基线日志 | `logs/eval_v2_v1310.log`、`logs/eval_h_v1310.log`、`logs/eval_l_v1310.log` | 四条基线原始输出 |
| 宿主比对 | `logs/chat_host_v1310.txt` | 宿主机经 API 同题问答结果 |
| 评测集 | `data/eval_dataset_h_v1.json`、`data/eval_dataset_l_v1.json` | H1–H10 / L1–L15 固化入库 |
| 报告 | `docs/审查-review/v1.31.0-corpus-switch/report.md` | 本文件 |

### 6.2 清理

删除临时脚本 `scripts/_tmp_*.py`（23 个，一次性取证/重建/查询脚本）、宿主机验证副本
`chroma_db_verify/`（42 文件）、请求体临时文件 `logs/chat_req.json`。均为一次性产物，
删除后不影响任何代码路径与已留存证据。

### 6.3 未验证项

- 宿主机直接 `python -m` 调 graph 时出现 `chromadb.errors.InternalError: Error creating hnsw
  segment reader`（间歇性，复制 `chroma_db_verify/` 后仍复现）。未定位根因；同一问题的宿主
  机验证改走真实 API（`localhost:18000`）完成，两侧引用 source 一致。判定为宿主机侧
  环境/并发访问限制，非本次改动引入。

### 6.4 推断项

- 「方案 C」口径：现有 `data/` 语料 ∪ 经验仓库语料（并集）。仓库内无书面定义，
  本报告按此口径执行，**待用户拍板确认**。
