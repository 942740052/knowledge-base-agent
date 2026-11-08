# Text2SQL 真实准确率 5 类失败模式：从 EX 0.48 到 0.88

> 来源：项目 C（数据分析 Agent · Text2SQL），2026-10-25 实测 60 题评测集
> 适用：任何"让大模型写 SQL 查结构化数据"的项目（Text2SQL / NL2SQL / BI 问答）
> 关联：[数据分析 Agent 交接文档](../../../学习/数据分析Agent-text2sql-agent/docs/计划-plan/交接文档-handover.md)

---

## 0 一句话结论

**LLM 写 SQL 的准确率瓶颈，八成不是"模型不够聪明"，而是系统没告诉它该知道的 6 件事。**
其中 5 件属于**提示词级**（说清就行），第 6 件属于**架构级**——聚合粒度对不齐，光靠措辞永远修不好，
必须把指标口径做成带粒度约束的片段注入。补齐后同一模型 EX 从 **0.4833 → 0.9667（+48 个百分点）**，
全程不换模型、不微调。

---

## 1 先建立"可归因"的评测，再谈优化

**不要**只看一个 EX 数字就调提示词。必须先能回答"这题为什么错"。

```python
# 每题 dump 五样东西：问题 / gold SQL / 预测 SQL / 安全闸改写后的 SQL / 结果差异
rows.append({
    "id": case.id, "question": case.question,
    "gold_sql": case.gold_sql,
    "pred_sql": str(state.get("sql_query").sql),      # ← 模型原样输出
    "final_sql": str(state.get("guard").final_sql),   # ← 补过 LIMIT 的
    "detail": mismatch_detail(result, gold),          # 首处差异（行/列/值）
})
```

**坑**：一开始 dump 出来 `pred_sql` 全是空字符串——读错了状态键（`state["sql"]` 不存在，真名是 `state["sql_query"].sql`）。归因前先确认 dump 非空，否则会拿"空原因"去猜。

归因时按失败原因**聚类**，而不是逐题修。60 题里 29 题失败，聚下来只有 5 类 + 1 个 bug。

---

## 2 五类失败模式（按影响排序）

### ① 提示词里的"保护性规则"被当硬约束照做 → Top-N 全线失分

```text
规则原文：不要自己加 LIMIT，系统会统一追加。   ← 为了防全表扫描
后果：问"成交额最高的 5 个商品" → 返回全部 200 个商品（200 行 vs 5 行）
```

**修法**：把"系统兜底"和"语义要求"分开写清楚。

```text
系统会给结果兜底追加 LIMIT 500，但这不代表你不要写 LIMIT：
问「最高/最多/前 N 个」时必须写 ORDER BY 指标 DESC LIMIT n。
```

> 教训：**任何写给模型的"不要做 X"都要说明适用边界**，否则会连合法场景一起禁掉。

### ② 状态过滤规则泛化过头 → 计数类全错

业务上"有效订单"= `status IN ('paid','shipped','done','refunded')`，提示词写了"统计卖了多少必须过滤状态"，模型把它套到了**所有**统计上：

```sql
-- 问："自有渠道产生了多少订单"      gold: 2994
SELECT COUNT(*) FROM orders o JOIN channels c ... WHERE c.channel_type='自有'
  AND o.status IN ('paid','shipped','done','refunded')   -- 模型多加的 → 2607
```

**修法**：规则要带**指标类型限定**——只有金额类（GMV/销售额/客单价）过滤状态，计数类（订单数/用户数/笔数）不过滤。

### ③ 模型不知道"今天是哪天" → 所有相对时间错位

demo 库数据到 `2026-10-24`，模型用 `date('now')` 算"最近 7 天" → 窗口落在没人下单的日期上，返回 6 行（gold 7 行）。

**修法**：把数据的时间覆盖区间作为**事实**注入提示词。

```python
facts.append(f"orders.order_date 覆盖 {min_date} ~ {max_date}，数据最新日期是 {max_date}")
# 提示词：相对时间以「数据事实」里的最新日期为基准，不要用 date('now')
```

### ④ 模型把中文当列值 → 恒 0 行

```sql
WHERE member_level = '金卡'     -- 库里存的是 gold / silver / normal → 0 行，静默失败
```

**修法**：注入低基数列的实际取值（`SELECT DISTINCT`，代价 < 5 ms）。

```text
users.member_level 只可能是：gold / silver / normal
orders.status 只可能是：cancelled / created / done / paid / refunded / shipped
```

> 这类错误最阴：**SQL 合法、执行成功、结果是 0**，不报错所以自修复轮也救不回来。

### ⑤ 比率乘 100 / 选列口径不一

- `12.46`（百分数）vs gold `0.0854`（小数）→ 提示词必须写死"比率一律返回 0~1 小数"；
- "退款金额最高的 5 笔" gold 要 `refund_id, order_id, amount`，模型只给两列 → 提示词要写清"问'是谁/哪一笔'才加标识列，问'哪些商品'只要名称列"。

---

### ⑥ 【最隐蔽】聚合粒度不一致 → 退款/退货类指标系统性偏小

前 5 类都能靠提示词修，这一类**必须改代码里的指标片段**。现象：多表 JOIN 类只有 7/10，问「各省份净销售额」：

```sql
-- 预测（看着完全正常，其实错）
SUM(oi.quantity * oi.unit_price) - COALESCE(SUM(rf.amt), 0)
FROM orders o JOIN order_items oi ON oi.order_id = o.order_id
LEFT JOIN (SELECT order_id, SUM(amount) AS amt FROM refunds GROUP BY order_id) rf
       ON rf.order_id = o.order_id
GROUP BY r.province

-- 标准答案：金额侧先聚到订单粒度，再 JOIN 退款
WITH item_amt AS (SELECT o.order_id, o.user_id, SUM(oi.quantity*oi.unit_price) AS amt
                  FROM orders o JOIN order_items oi ON oi.order_id=o.order_id
                  WHERE o.status IN (...) GROUP BY o.order_id),
     refund_amt AS (SELECT order_id, SUM(amount) AS amt FROM refunds GROUP BY order_id)
SELECT r.province, SUM(i.amt) - COALESCE(SUM(rf.amt), 0) ...
FROM item_amt i LEFT JOIN refund_amt rf ON rf.order_id = i.order_id GROUP BY r.province
```

**一条订单有 3 条明细时，`rf.amt` 在那 3 行上各出现一次 → 退款被减了 3 次** → 872061 vs 963902。
SQL 合法、不报错、只偏低，**提示词怎么强调"退款按维度归属"都没用**，因为模型不知道"粒度"这回事。

**修法**：把指标口径从「表达式」升级为「**带粒度约束的片段**」注入提示词——

```python
sql_snippet = (
    "净销售额 = SUM(i.amt) - COALESCE(SUM(rf.amt), 0)，两侧粒度都取订单、先各自聚合再 LEFT JOIN："
    "item_amt AS (SELECT o.order_id, ..., SUM(oi.quantity*oi.unit_price) AS amt FROM orders o "
    "JOIN order_items oi ON ... WHERE o.status IN (...) GROUP BY o.order_id)；"
    "refund_amt AS (SELECT order_id, SUM(amount) AS amt FROM refunds GROUP BY order_id)；"
    "再 SELECT 分组列, SUM(i.amt)-COALESCE(SUM(rf.amt),0) ... LEFT JOIN refund_amt rf ON rf.order_id=i.order_id"
)
```

这一改，多表 JOIN 从 **0.70 → 0.90**（连跑三次稳定），总 EX 0.8833 → **0.9667**。

> 通用教训：**凡是"减掉另一张表金额"的指标，先问两侧粒度是否一致**（明细 vs 订单、订单 vs 用户）。
> 这类错误不会被 SQL 校验器抓到，也不会报错，只能靠"看数字比预期小多少"发现。



```sql
WITH refund AS (SELECT o.channel_id, SUM(r.amount) AS amount FROM orders o
                JOIN refunds r ON r.order_id = o.order_id GROUP BY o.channel_id)   -- 这里的 r = refunds
SELECT c.channel_name, r.amount FROM channels c LEFT JOIN refund r ON ...           -- 这里的 r = CTE refund
```

预校验器用**全局字典** `alias → 真实表名`，同一个 `r` 被两个作用域覆盖，结果把外层的 `r.channel_id` 判成 `refunds.channel_id`（该列不存在）→ **一条完全合法的只读查询被拒答**。

**修法（工程取舍）**：别名冲突时**不校验**。宁可漏检（执行期报错还有自修复兜底），也不能误杀——误杀是用户直接看不到结果，且无法自愈。

> 通用原则：**校验器的假阳性成本高于假阴性**，特别是后面还有一层执行期兜底时。

---

## 4 迭代节奏与数字

| 轮次 | 改动 | EX |
|---|---|---|
| 基线 | 无 | 0.4833（29/60） |
| 1 | 5 条提示词规则 + 数据事实注入 + 指标 snippet 与文档对齐 | 0.8333（50/60） |
| 2 | validator 作用域修复 + 分组退款归属 + 标识列口径 | 0.8667（52/60） |
| 3 | 商品/品类不带 id + "商品数量"语义澄清 | **0.9000**（54/60） |
| 复核 | 官方评测命令（同提示词） | **0.8833**（53/60） |

**每轮只改一类，改完立刻跑全量**——否则无法判断是哪条规则起的作用，容易越调越乱。

**非确定性**：deepseek-chat 即使 temperature=0，重复跑也有 ±1~2 题抖动（并列值 `LIMIT` 截断、同分排序）。对外口径写区间（"0.88~0.90"），不要报单次最高值。

---

## 4.5 第二轮加固战绩（把上述 ⑥ 修掉之后）

| 轮次 | 改动 | EX | 多表 JOIN |
|---|---|---|---|
| 第一轮收尾 | 提示词 5 类 + 数据事实注入 | 0.8833 | 0.70 |
| 第二轮 1 | 指标片段粒度对齐（⑥）+ 「最近 N 天」= 含首日 N 天 + J08 gold 口径纠错 | 0.9500 | 0.90 |
| 第二轮 2 | 再补选列口径（「下单最多的用户」带 city） | 0.9667 | 0.90 |
| 官方复核 | `eval --mode llm` 同提示词 | **0.9667** | **0.90** |

> 中途踩的坑：一度把「最近 N 天」写成 `>= date(max,'-N days')`，多算一天，当场挂掉 4 题
> （F02/M01/M05/M08）。**改成 `-(N-1)` 立刻全部恢复**——这说明窗口口径必须先查 gold 用哪种约定，
> 不能凭直觉。同一轮里还试过加第 14 条规则（退款按订单日期归属），结果让 R05/R07/J08 三题回退，
> 已按「每轮只改一类 + 前后对比」纪律回滚。

## 5 复查清单（照做即可复现）

- [ ] 是否有 **每题 SQL dump**？（没有就先建，别急着调提示词）
- [ ] 提示词里的"不要做 X"是否都写明了**适用边界**？
- [ ] 相对时间是否注入了**数据最新日期**（而不是 `date('now')`）？
- [ ] 枚举列是否注入了**实际取值**？（中文/英文/大小写必须与库一致）
- [ ] 比率类是否明确**小数还是百分数**？
- [ ] 指标口径（净额/毛额、分母是谁）代码与文档**是否一致**？（我这边客单价代码用毛额、文档写净额，白丢 3 题）
- [ ] 预校验器的假阳性是否做过**回归**？（合法 CTE + 别名复用）
- [ ] 结果比较是否**只比结果集**（列数 + 行多重集 + 数值容差 + 字符串 trim/casefold）？比 SQL 写法会误判正确解。

---

## 6 未解决的遗留（诚实记录）

| 项 | 现状 | 原因 |
|---|---|---|
| 多表 JOIN | 7/10 | "按维度算净额时退款归属哪个维度"存在判断分歧；正解是把口径做成**系统注入的 WITH 模板**，不让模型自由拼 |
| "本季度"歧义 | 8/10（时间类） | 数据只到 10-23，模型取 Q4（含 10 月），gold 取最近完整季度 Q3 —— 属评测集口径待澄清 |
| 并列截断 | 每轮 1~2 题 | `ORDER BY 指标 DESC LIMIT 10` 在第 10/11 名同值时结果不确定（gold 自己也不稳定），应给 gold 加稳定 tie-break |

---

## 7 第三轮尝试与回退（2026-10-25，如实记录）

回退后基线：**58~59/60（0.9667~0.9833）**，两轮实测；失败仅 J04（口径澄清，设计内）偶尔 + R07（比率列数）。

### 7.1 起因：示例题的口径漂移

前端示例按钮「已完成的订单有多少单」（= 评测题 F01）两次抽样中**一次答对（2517 = status='done'）、一次答错（5000 = 全表 COUNT）**。
提示词原本写了「问题说『已完成的订单』时才按该状态过滤」，但模型仍会漏。

### 7.2 试过的两个修法（都降分，已回退）

| 修法 | 结果 | 归因 |
|---|---|---|
| 把状态词映射写死（已完成→done / 已支付→paid …）+ 引入「销量类也要过滤状态」 | 56~57/60（**降 2 题**） | 「销量类」概念把 T07「商品数量最多的3个品类」误导成销量 666（标准 17），并连带 M04/R07 |
| 再加「Top-N 并列必须追加次级排序键」+ 给 gold 的 T02/T04 加 tie-break | 56/60（**稳定回归**，两轮错误值完全一致） | 规则 2 指引干扰了 topn 题；gold 加 tie-break 后模型不跟次级键反而更容易对不上 |

### 7.3 关键教训

1. **「计数类不过滤」这条规矩很脆**：一旦扩展成「销量类也要过滤」，模型会把「商品数量」「件数」这类**计数**误归为「销量」→ 直接错答案。要改就得把「计数 vs 求和」的边界写死，并且**逐题回归**。
2. **gold 加确定性 tie-break 是双刃剑**：标准答案唯一了，但模型不跟着写次级排序时，并列处反而更容易撞车 → EX 下降。要加必须**同时**让模型也产出同样 tie-break，否则不如不加。
3. **±1~2 题的波动会掩盖真实变化**：判断一次改动好坏至少要跑 **2~3 轮**看失败项是否稳定复现（本次两轮 56/60 且错误值逐字相同，才敢断定是回归而非波动）。
4. **回退也是一种交付**：这轮 40 分钟的调优净收益为负，回退到基线并记录原因，比硬留一个「看起来更严谨」的提示词强。

### 7.4 若还要再试，建议方向

- 不用自然语言规则，改用**结构化消歧前置**：问题里识别到状态词后，直接在 Schema Linking 阶段注入 `status = 'done'` 的 WHERE 片段（不靠模型自觉）。
- 或给 F01 这类题加 **1 条 few-shot 示例**（问 + gold SQL），用示例代替规则描述。
- tie-break 若要做，就走「gold 与提示词同时确定化 + 连跑 3 轮验证」，不要单边改。