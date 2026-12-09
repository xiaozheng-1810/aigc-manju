#!/usr/bin/env bash
# P1 验收冒烟（Linux/容器栈）：四阶段 → 成片 → 账本闭环（等价 e2e-r2 核心断言）
set -u
export MSYS_NO_PATHCONV=1   # Git Bash 会把 /app/... 参数转成 Windows 路径，docker exec 会 ls 错地方
B="${HUANMU_SMOKE_BASE:-http://127.0.0.1:8080}"
fail=0
ck() { if [ "$2" = "1" ]; then echo "PASS  $1"; else echo "FAIL  $1"; fail=$((fail+1)); fi; }
post() { printf '%s' "$2" > "$BODY_FILE"; curl -s -X POST "$B$1" -H 'Content-Type: application/json' -d @"$(cygpath -w "$BODY_FILE")"; }
gate() { post "/api/runs/$1/gates/$2/decision" '{"decision":"APPROVE"}' > /dev/null; }
jqv() { "${JQ_PY:-python3}" -c "import sys,json;d=json.load(sys.stdin);print($1)"; }
BODY_FILE=$(mktemp)   # Git Bash curl argv 中文转码丢字，body 一律走文件
trap 'rm -f "$BODY_FILE"' EXIT

PID=$(post /api/projects '{"name":"P1 容器冒烟","topic":"外门弟子沈青梧受辱后觉醒上古剑脉，宗门大比夺回玄铁令","genre":"修仙","targetSec":24,"budgetCredit":600}' | jqv 'd["data"]["projectId"]')
ck "创建项目" "$([ -n "$PID" ] && echo 1 || echo 0)"
M=$(post /api/runs "{\"projectId\":$PID,\"stage\":\"MARKET\"}" | jqv 'd["data"]["runNo"]'); gate "$M" market.report
S=$(post /api/runs "{\"projectId\":$PID,\"stage\":\"STORY\"}" | jqv 'd["data"]["runNo"]'); gate "$S" story.outline; gate "$S" story.script
SB=$(post /api/storyboards/compile "{\"runNo\":\"$S\",\"episodeNo\":1,\"targetSec\":24}" | jqv 'd["data"]["storyboardId"]')
ck "编译产出分镜稿" "$([ -n "$SB" ] && echo 1 || echo 0)"
BD=$(post /api/runs "{\"projectId\":$PID,\"stage\":\"BOARD\"}" | jqv 'd["data"]["runNo"]'); gate "$BD" board.assets; gate "$BD" board.confirm
MD=$(post /api/runs "{\"projectId\":$PID,\"stage\":\"MEDIA\"}" | jqv 'd["data"]["runNo"]')
gate "$MD" media.sample; gate "$MD" media.edit; gate "$MD" media.final
ST=$(curl -s "$B/api/runs/$MD" | jqv 'd["data"]["status"]')
ck "MEDIA 终态 SUCCEEDED" "$([ "$ST" = "SUCCEEDED" ] && echo 1 || echo 0)"
docker exec "$(docker ps -qf name=control-plane)" ls "/app/data/runs/$MD/media/film.mp4" > /dev/null 2>&1
ck "成片落盘（容器卷）" "$([ $? = 0 ] && echo 1 || echo 0)"
EV=$(post /api/evals/runs '{"suiteCode":"manju-core","split":"ALL"}' | jqv 'd["data"]["verdict"]')
ck "评测回归门 PASS" "$([ "$EV" = "PASS" ] && echo 1 || echo 0)"
[ $fail = 0 ] && echo "RESULT: ALL PASS" || echo "RESULT: $fail FAIL"
exit $fail