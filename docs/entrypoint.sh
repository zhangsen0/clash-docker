#!/bin/sh
# Clash 容器启动脚本（全功能容器化，不依赖宿主机任何脚本/cron/iptables）
# 1) 投放配置与规则集种子  2) 启动 clash  3) 启动规则维护服务(9097)  4) 30s 巡检
# 说明：镜像内无 iptables，因此 DNS 直接监听 53，不再需要宿主机 53->1053 重定向

set -u

CLASH_DIR=/root/.config/clash
SEED_DIR=/app/config/ruleset
LOG_DIR=/app/config/logs
HEALTH_LOG="$LOG_DIR/clash-health.log"
RULEUI_LOG="$LOG_DIR/ruleui.log"
RULEUI_PORT=9097

mkdir -p "$CLASH_DIR" "$CLASH_DIR/ruleset" "$LOG_DIR"
cp -f /app/config/config.yaml "$CLASH_DIR/config.yaml"

# 规则集种子：先放本地副本，保证断网/源故障时也能正常启动
# 之后 mihomo 按 interval(24h) 自行更新；最新版本可用 clash-rules save 回写为种子
#   *.txt  = 远程规则集（gfw/proxy/direct/private）
#   *.yaml = 面板「规则维护」写入的自定义规则集（custom-*）
for f in "$SEED_DIR"/*.txt "$SEED_DIR"/*.yaml; do
  [ -f "$f" ] && cp -f "$f" "$CLASH_DIR/ruleset/" 2>/dev/null
done
# 兜底：自定义规则集缺失时建空集，避免 clash 启动时报 provider 文件不存在
for t in proxy direct; do
  f="$CLASH_DIR/ruleset/custom-$t.yaml"
  [ -f "$f" ] || printf 'payload: []\n' > "$f"
  [ -f "$SEED_DIR/custom-$t.yaml" ] || printf 'payload: []\n' > "$SEED_DIR/custom-$t.yaml"
done

# 容器内规则运维命令（不再在宿主机留文件）
if [ -f /app/config/ruleui/clash-rules ]; then
  cp -f /app/config/ruleui/clash-rules /usr/local/bin/clash-rules
  chmod 755 /usr/local/bin/clash-rules
fi

# 规则维护后端（面板页面 :9090/ui/rules.html 的后端，监听 9097）
start_ruleui() {
  python3 /app/config/ruleui/server.py >> "$RULEUI_LOG" 2>&1 &
  RULEUI_PID=$!
}
start_ruleui

# clash 主进程转后台，便于巡检进程守护
/usr/local/bin/clash -d "$CLASH_DIR" -ext-ui dashboard &
CLASH_PID=$!

monitor() {
  fail=0
  while true; do
    sleep 30
    api=0
    dns=0
    curl -s --connect-timeout 3 http://127.0.0.1:9090/ >/dev/null 2>&1 && api=1
    nslookup www.gstatic.com 127.0.0.1 >/dev/null 2>&1 && dns=1
    ts=$(date '+%Y-%m-%d %H:%M:%S')

    if [ "$api" -eq 1 ] || [ "$dns" -eq 1 ]; then
      fail=0
    else
      fail=$((fail + 1))
      echo "[$ts] UNHEALTHY api=$api dns=$dns ($fail/3)" >> "$HEALTH_LOG"
      if [ "$fail" -ge 3 ]; then
        echo "[$ts] *** restart clash (container restart policy will revive it) ***" >> "$HEALTH_LOG"
        kill -TERM "$CLASH_PID" 2>/dev/null
        exit 0
      fi
    fi

    # 规则维护服务兜底：挂了就地拉起（不影响 clash 与分流）
    if ! curl -s --connect-timeout 2 "http://127.0.0.1:$RULEUI_PORT/health" >/dev/null 2>&1; then
      echo "[$ts] ruleui down, restarting" >> "$HEALTH_LOG"
      kill "$RULEUI_PID" 2>/dev/null
      start_ruleui
    fi

    # 日志自限 1MB，超限保留末尾 200KB
    for lg in "$HEALTH_LOG" "$RULEUI_LOG"; do
      [ -f "$lg" ] || continue
      size=$(wc -c < "$lg" 2>/dev/null || echo 0)
      if [ "$size" -gt 1048576 ]; then
        tail -c 200000 "$lg" > "$lg.tmp" 2>/dev/null && mv "$lg.tmp" "$lg"
      fi
    done
  done
}

monitor &

wait "$CLASH_PID"
