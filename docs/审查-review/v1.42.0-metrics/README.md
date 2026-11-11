# v1.42.0 指标证据归档

> 归档日期：2026-11-12
> 用途：为 [指标卡-metrics-card.md](../../计划-plan/指标卡-metrics-card.md) 的每个数字提供可追溯的原始输出。
> 原始位置：`logs/_diag/`（该目录被 `.gitignore` 忽略，仅本地存在，可丢弃；本目录是入库副本）。

## 这批文件是什么

v1.42.0 双口径评测（官方 `passed` / 严格 `strict_passed`）与模板重排改动的**原始命令输出**，未经二次编辑。指标卡只引用能在此处找到的数字。

| 文件 | 内容 | 指标卡对应 |
|---|---|---|
| `emp_baseline_dual_v142.log` | 员工题集 138 正 + 16 负双口径汇总与逐题结果 | §2 员工正向 / 拒答；§4 第 1、2 条 |
| `emp_baseline_result.json` | 员工题集逐题明细（含 `passed` / `strict_passed` / `refuse_signal`） | §2 员工严格；§4 第 2 条 |
| `emp_baseline_result_before_v142.json` | 模板改动前的员工基线，用于 125→127 逐题对比 | §6 清单 |
| `eval_v2_dual_v142.log` | 管理员 v2 89 题双口径（补 `source` 前的 NA 快照） | §2 v2 正向 / 负向 |
| `eval_v2_after_source.log` | v2 补 `source` 后复跑（官方 67/67 + 22/22，严格 67/67） | §2 v2 严格；§3.4；§7 |
| `eval_h_dual_v142.log` | H 硬负例 10 题双口径 | §2 H |
| `eval_l_dual_v142.log` | L 长尾负例 15 题双口径 | §2 L |
| `pytest_all_dual_v142.log` | 全量 `pytest -q` 输出（528 passed / 29 skipped） | §2 单元测试；§5 |
| `stability_template_prefix.txt` | 两道模板题各 3 次重排分数与名次 | §2 模板稳定性；§3.3 |
| `template_recall_diag.txt` | 模板短块字符数 / 裸送评分诊断 | §4 第 3 条 |
| `template_rank_diag.txt` | 两篇模板短文在向量 / BM25 通道的全量名次 | §4 第 4 条 |
| `template_fix_sim.txt` | 「文件名前置」方案模拟（含 20 道非模板题副作用） | §4 第 5 条 |
| `v2_fill_source.txt` | v2 题集 `source` 回填的逐题校验输出 | §7 |
| `v2_source_map.txt` | v2 题集 source/section 枚举，用于同名节核对 | §4 第 6 条；§7 |

## 复现说明

- 评测命令：`python src/main.py eval --dataset data/eval_dataset_v2.json`（H/L 同理换数据集）。
- 员工基线：`python scripts/run_emp_baseline.py`（visible = 107 篇已发布）。
- 单测：`.venv\Scripts\python.exe -m pytest -q`。

## 注意

- 本目录文件是**快照**，不随代码演进重跑；引用时须连同口径一起引用（见指标卡 §1）。
- `logs/_diag/` 下的同名文件是同一份内容的本地副本，删除不影响本目录。
