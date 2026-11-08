# Git 工作流规范（git-workflow）

> 创建日期：2026-10-19
> 最后更新：2026-10-19
> 关联模块：通用开发

---

## 一、背景

多个长期项目（毕业设计 + 求职项目，周期 7 个月+）需要版本管理，且要求**历史版本随时可回退**。目标：master 始终最新，每次推送前把上一版本定格为备份分支，形成可回溯的版本时间线。

---

## 二、核心经验

### 2.1 版本快照分支工作流

- **master = 最新版本**：clone 下来就是最新代码，不用找分支。
- **每次推送前，`backup/vX.Y.Z` 快照上一版本**：从上次 tag 创建备份分支，历史版本随时可回退。
- **分支 + tag 双重快照**：各存一份，误删其一仍可回溯。
- **分支比 tag 显眼**：Gitee 网页上备份分支直接列在分支列表，回退/对比一眼可见。

### 2.2 标准推送 6 步（从 v0.1.0 更新到 v0.2.0 为例）

```
1. 开发完成，确认本次推送内容
2. 备份上一版本：git branch backup/v0.1.0 v0.1.0
3. 提交新内容：  git add . ; git commit -m "feat: 本次更新描述"
4. 打新版本 tag： git tag -a v0.2.0 -m "本次更新描述"
5. 推送 master + tag：git push origin master --tags
6. 推送备份分支：  git push origin backup/v0.1.0
```

### 2.3 提交信息规范（conventional commits）

`类型: 描述`，类型 = `feat`(新功能) / `fix`(修复) / `docs`(文档) / `refactor`(重构) / `chore`(杂项)。保证几个月后翻历史也能看懂每步干了什么。

---

## 三、实践示例

```bash
# 首次提交（无上一版本，不建 backup 分支）
git init
git add .
git commit -m "初始化：项目骨架"
git tag -a v0.1.0 -m "框架搭建"
git remote add origin https://gitee.com/<user>/<repo>.git
git push -u origin master --tags

# 第二次推送（应用快照工作流）
git branch backup/v0.1.0 v0.1.0        # 定格上一版本
git add .
git commit -m "feat: 新增 xxx 模块"
git tag -a v0.1.1 -m "新增 xxx 模块"
git push origin master --tags
git push origin backup/v0.1.0
```

---

## 四、踩坑记录

| 问题 | 原因 | 解决方案 |
|------|------|---------|
| PowerShell 中 `$id1='-c user.name=xx'` 变量展开后报 `unknown option: -c user.name=xx` | 变量把 `-c` 和值拼成**带空格的单个参数**，git 无法解析 | 用字面量 `-c "user.name=xx"`，不要用变量存 `-c` 参数 |
| 空目录（src/tests）不进 git | git 不追踪空目录 | 每个空目录放 `.gitkeep` 占位 |
| `LF will be replaced by CRLF` warning | Windows 换行符差异 | 正常现象，忽略即可 |
| 临时身份提交（不想改全局 config） | 全局未配 user.name/email | 用 `git -c "user.name=xx" -c "user.email=xx" commit` 单次指定，不落 config |

---

## 五、关联资源

- 相关文档：企业知识库 Agent 项目 `docs/计划-plan/Git工作流规范-git-workflow.md`
- 适用项目：企业知识库 Agent / 深度研究 Agent / 数据分析 Agent

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-10-19 | 初始创建，沉淀版本快照分支工作流 + PowerShell 踩坑 |
