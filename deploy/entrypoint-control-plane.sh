#!/bin/sh
# 容器首启：建库/迁移（幂等）→ 起控制面
set -e
cd /app
uv run --python 3.14 --no-project python scripts/init-db.py --db /app/db/manju.db
exec java -jar /app/app.jar