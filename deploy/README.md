# 公网部署（P2，TLS 反代）

本目录提供两种 nginx 形态：

- `nginx.conf`：一期本机演示（明文 80，仅回环开放端口，提供 React 工作台和控制面 API），`docker-compose.yml` 默认使用。
- `nginx-tls.conf` + `compose-tls.override.yml`：公网部署形态（80→443 跳转、TLS1.2/1.3、HSTS 等安全头、`/api` 每 IP 限流 10r/s 突发 20、透传 `X-API-Key`/`Authorization`、控制面与网关只绑 127.0.0.1）。

## 步骤

1. 生成/放置证书到 `deploy/certs/fullchain.pem` 与 `deploy/certs/privkey.pem`：

   ```bash
   mkdir -p deploy/certs
   openssl req -x509 -newkey rsa:2048 -nodes -days 365 -subj "/CN=huanmu.local" \
     -keyout deploy/certs/privkey.pem -out deploy/certs/fullchain.pem
   ```

   生产环境请换 Let's Encrypt 等可信证书（`certbot certonly --webroot ...`），并把 `deploy/certs` 挂载为只读卷。

2. 在进程环境中设置随机长密钥 `HUANMU_BOOTSTRAP_KEY`，不要写入仓库。TLS 配置强制开启认证，空库首启用该密钥创建管理员。已有用户时继续使用原有密钥。配置缺失会在 Compose 解析阶段停止。

3. 构建并启动工作台、控制面和内部媒体网关。

   ```bash
   docker compose -f deploy/docker-compose.yml -f deploy/compose-tls.override.yml up -d --build
   ```

4. 打开 HTTPS 首页输入 API 密钥。浏览器使用同源 HttpOnly 会话，空闲 30 分钟过期。MCP 通过 `HUANMU_PLANE` 和 `HUANMU_API_KEY` 连接控制面。认证开启时仅列出本人项目，历史无主项目需先由管理员核对归属。

5. 在容器内运行 `nginx -t`，验证 HTTP 跳转、无凭据 401、跨用户 403、本人视频 Range 206，以及 /media/ 和 /gw/ 返回 404。证书私钥只读挂载。默认明文演示栈仅限本机使用。

## 隔离验收

在仓库根目录运行 `python scripts/e2e-tls-smoke.py` 校验合并配置。加 `--run` 后使用本机 Docker 和 OpenSSL 创建临时证书、独立数据库卷、随机回环端口与独立项目。脚本只清理本次项目和临时数据。视频 Range 测试使用固定字节，实际播放由 `scripts/studio-browser-check.py` 单独验证。
