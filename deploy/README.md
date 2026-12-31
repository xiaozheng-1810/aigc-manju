# 公网部署（P2，TLS 反代）

本目录提供两种 nginx 形态：

- `nginx.conf`：一期本机演示（明文 80，直接反代控制面/网关），`docker-compose.yml` 默认使用。
- `nginx-tls.conf` + `compose-tls.override.yml`：公网部署形态（80→443 跳转、TLS1.2/1.3、HSTS 等安全头、`/api` 每 IP 限流 10r/s 突发 20、透传 `X-API-Key`/`Authorization`、控制面与网关只绑 127.0.0.1）。

## 步骤

1. 生成/放置证书到 `deploy/certs/fullchain.pem` 与 `deploy/certs/privkey.pem`：

   ```bash
   mkdir -p deploy/certs
   openssl req -x509 -newkey rsa:2048 -nodes -days 365 -subj "/CN=huanmu.local" \
     -keyout deploy/certs/privkey.pem -out deploy/certs/fullchain.pem
   ```

   生产环境请换 Let's Encrypt 等可信证书（`certbot certonly --webroot ...`），并把 `deploy/certs` 挂载为只读卷。

2. 以 TLS override 启动：

   ```bash
   docker compose -f deploy/docker-compose.yml -f deploy/compose-tls.override.yml up -d
   ```

3. 开启多用户认证（P2 认证默认关闭；公网**必须**打开）：

   ```yaml
   # 在 compose 的 control-plane.environment 追加：
   HUANMU_AUTH_ENABLED: "true"
   HUANMU_BOOTSTRAP_KEY: "<随机长密钥，首启建 admin>"
   ```

4. 通过 `https://<host>/api/...` 访问，请求带 `X-API-Key: <key>`（或 `Authorization: Bearer <key>`）。无 key/错 key 返回 401，跨用户访问他人项目/运行返回 403。

5. 验证（无 Docker 也可静态校验配置）：

   ```bash
   nginx -t -c /path/to/nginx.conf   # 本机装了 nginx 时
   ```

## 说明与边界

- 控制面/网关不再直接暴露公网（仅 127.0.0.1）；nginx 在同一 compose 网络内按服务名反代。
- 仍有 ✅ 本机实测的认证/行级隔离 + 本文件为配置文件（**本机无 nginx/Docker，未做容器内 443 实跑验收**）；上公网前请在目标主机 `nginx -t` 并做一次 401/403 + 跨用户 403 实测。
- TLS 证书自动续期（certbot timer / acme.sh）不在仓库内，按目标主机环境接入。
