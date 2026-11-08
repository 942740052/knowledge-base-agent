# 企业知识库 Agent —— 前端镜像（v1.31.0）
# 多阶段：Node 构建静态资源 → nginx 托管并反代 /api 到 backend。
FROM node:20-alpine AS build

# npm 源可覆盖（默认国内镜像；海外环境用 --build-arg NPM_REGISTRY=https://registry.npmjs.org）
ARG NPM_REGISTRY=https://registry.npmmirror.com

WORKDIR /app
COPY package*.json ./
RUN npm ci --registry=${NPM_REGISTRY}
COPY . .
RUN npm run build

FROM nginx:1.27-alpine

COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80
