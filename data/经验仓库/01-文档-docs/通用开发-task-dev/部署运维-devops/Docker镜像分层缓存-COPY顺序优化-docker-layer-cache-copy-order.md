# Docker镜像分层缓存：COPY顺序优化

> 创建日期：2026-10-16
> 最后更新：2026-10-16
> 关联模块：通用开发（部署运维/环境与容器/Docker镜像构建）
> 标签：`部署运维/环境与容器/Docker镜像构建`、`[场景]实战踩坑`、`[场景]最佳实践`、`[技术栈]Docker`、`[技术栈]npm`、`[复杂度]入门`
> 成熟度：`已验证`

---

## 一、背景

Docker 镜像构建时，把 `COPY . .` 放在 `npm install` 之前，导致每次改代码（哪怕只改一行业务代码）都触发依赖重装，构建时间大幅增加、层缓存完全失效。需要利用 Docker 分层缓存机制优化 COPY 顺序，让依赖安装层在源码变更时保持缓存命中。

---

## 二、核心经验

### 2.1 问题根因：COPY . . 会使后续所有层缓存失效

Docker 每条指令生成一层，缓存按指令顺序匹配复用。`COPY . .` 把全部源码拷入镜像，源码一变该层哈希变化，其后的 `npm install` 层即使内容没变也无法复用缓存，必须重新执行。

### 2.2 正确做法：先 COPY 依赖清单，再 install，最后 COPY 源码

利用"依赖清单（package.json / package-lock.json）改动频率远低于源码"这一事实，把依赖安装层前置：

1. 先 `COPY package.json package-lock.json ./`
2. 再 `RUN npm install`（依赖不变则命中缓存）
3. 最后 `COPY . .`（只有源码层失效，依赖层照常复用）

这样改代码时只重建源码层，不再重装依赖。

---

## 三、实践示例

```dockerfile
# 错误写法：COPY . . 在前，改代码必然重装依赖
FROM node:20-alpine
WORKDIR /app
COPY . .
RUN npm install
CMD ["node", "server.js"]
```

```dockerfile
# 正确写法：先 COPY 依赖清单再 install，最后 COPY 源码
FROM node:20-alpine
WORKDIR /app
# 1. 先拷贝依赖清单（变动少，缓存稳定）
COPY package.json package-lock.json ./
# 2. 安装依赖（依赖未变时命中缓存）
RUN npm install
# 3. 最后拷贝源码（仅此层随代码变更失效）
COPY . .
CMD ["node", "server.js"]
```

---

## 四、踩坑记录

| 问题 | 原因 | 解决方案 |
|------|------|---------|
| 每次改代码都要重装 npm 依赖，构建极慢 | `COPY . .` 放在 `npm install` 之前，源码变更使该层及其后所有层缓存失效 | 调整顺序：先 `COPY package.json package-lock.json` → `RUN npm install` → 最后 `COPY . .` |
| 依赖清单未变但 `npm install` 仍重新执行 | `COPY . .` 层先于安装层，源码哈希变化导致后续层无法复用缓存 | 将依赖清单单独前置 COPY，安装层紧跟其后 |
| 只改业务代码也触发全量依赖下载 | 层缓存按指令顺序匹配，前置的全量 COPY 破坏了安装层的缓存命中条件 | 依赖与源码分层拷贝，依赖层缓存与源码变更解耦 |

---

## 五、关联资源

- 相关 Agent：全栈开发经验库管理Agent（fullstack-librarian）
- 相关脚本：无
- 相关文档：暂无（检索确认库内无同类 Docker 构建经验条目，本文为该方向首条）

---

## 迭代记录

| 日期 | 变更说明 |
|------|---------|
| 2026-10-16 | 初始创建 |
