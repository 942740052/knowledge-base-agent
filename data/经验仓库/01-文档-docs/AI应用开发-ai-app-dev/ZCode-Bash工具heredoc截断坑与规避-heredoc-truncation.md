# ZCode Bash 工具 heredoc 截断坑与规避（AI 编码会话实战）

> 来源：企业知识库Agent v1.12.0 开发实战（2026-10-25），AI 助手（ZCode）在 Windows Git Bash 环境连续三次踩坑
> 关联：`LangGraph会话分叉图输入播种与E2E中文编码坑`（坑二同族：Windows shell 中文/长内容一律文件中转）

## 坑：Bash 工具的 heredoc 在长内容下被静默截断

**现象**：在 ZCode 的 Bash 工具里用 `python - << 'PYEOF'`（或 `cat >> file << 'EOF'`）传长脚本（实测 ~4.5KB 起就有风险，~9KB 必现），bash 报：

```
warning: here-document at line N delimited by end-of-file (wanted `PYEOF')
```

heredoc **没有找到结束标记**，把命令后面的所有内容（包括收尾的校验命令、甚至宿主注入的 `__zcode_status=$?`）全部吞进 heredoc 主体：

- 用 `python - << 'EOF'` 时 → Python 收到残缺脚本，`SyntaxError`（无害但任务失败）；
- 用 `cat >> file << 'EOF'` 时 → **目标文件被追加进垃圾内容直接损坏**（db.py 被写坏，靠截断修复才救回）。

**根因**：工具管道对超长命令的传输截断/换行规整发生在 heredoc 扫描之后无法重试——内容越长越容易在到达结束标记前被切断，且**无报错、静默吞尾**，是数据损坏型坑。

**规避纪律（AI 会话内写长内容一律如此）**：

1. **代码/文档内容 → Write 工具写临时文件**，再执行该文件：
   ```bash
   # 错误：python - << 'PYEOF' … 3KB+ … PYEOF
   # 正确：
   #   Write → D:\...\tmp\script.py（完整内容）
   #   Bash  → python script.py
   #   Bash  → cat appendix.py >> target.py   # 追加类编辑同样走文件
   ```
2. **Bash 工具内联脚本上限按 ~3KB 自警**：超过就拆批（v1.11 的 7KB 脚本成功属侥幸，v1.12 的 4.5KB 脚本即失败）；
3. **追加文件内容后必跑语法校验**：`python -c "import ast; ast.parse(open(f, encoding='utf-8').read())"`——本次靠它第一时间发现 db.py 损坏；
4. **heredoc 失败后的第一动作是查目标文件完整性**（`tail` + 语法校验），不是直接重试——截断型追加会把垃圾留在文件里，重试前必须先修复。

## 附：同族坑汇总（Windows shell 传内容三规则）

| 规则 | 来源 |
|---|---|
| 中文 → UTF-8 文件中转（GBK 管道损坏） | v1.10 E2E 坑（见同目录播种与编码文档） |
| 长内容（>3KB）→ Write 文件中转（heredoc 截断） | 本文 |
| 多行结构化编辑 → python 文件脚本（行级 replace），不用内联多行锚点 | v1.11/v1.12 前端改造实测 |
