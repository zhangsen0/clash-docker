#!/system/bin/sh
# ============================================================
# fake-ip 路由自愈脚本（IP 无关版 v2）
#
# 作用：把 LAN 设备访问 fake-ip(198.18.0.0/16) 的流量，
#       交给 Linux Deploy 里 Clash 的 TUN 处理。
#
# 特点：不写死任何内网 IP。
#   - 容器地址从 ds-br0 邻居表动态发现（容器 IP 变了自动跟随）
#   - 用 table 名(wlan0) 而不是 IP，手机自己换 IP 也不影响本脚本
#   - 每 30 秒自愈一次，开机由 KernelSU service.d 拉起
#
# 安装：/data/adb/service.d/10-fakeip-route.sh （权限 755）
# ============================================================

NET=198.18.0.0/16
TBL=23001
DEV=ds-br0
GW=172.28.0.1
LOG=/data/local/tmp/fakeip-route.log
IP=/system/bin/ip

log() {
    # 日志超过 64KB 就截半，避免长期运行吃满空间
    if [ -f "$LOG" ] && [ "$(stat -c %s "$LOG" 2>/dev/null || echo 0)" -gt 65536 ]; then
        tail -c 32768 "$LOG" > "$LOG.tmp" 2>/dev/null && mv "$LOG.tmp" "$LOG"
    fi
    echo "[$(date '+%F %T')] $*" >> "$LOG" 2>/dev/null
}

# ---------- 动态发现容器地址 ----------
find_peer() {
    P=$($IP neigh show dev "$DEV" 2>/dev/null \
        | awk -v gw="$GW" '$1 ~ /^172\.28\./ && $1 != gw && \
          ($NF=="REACHABLE" || $NF=="STALE" || $NF=="DELAY" || $NF=="PROBE") \
          {print $1; exit}')

    if [ -z "$P" ]; then
        # 邻居表空：ping 几个常见候选触发 ARP 学习
        for c in 172.28.210.176 172.28.100.2 172.28.0.2 172.28.1.2; do
            ping -c 1 -W 1 "$c" >/dev/null 2>&1
        done
        P=$($IP neigh show dev "$DEV" 2>/dev/null \
            | awk -v gw="$GW" '$1 ~ /^172\.28\./ && $1 != gw && $NF!="FAILED" \
              {print $1; exit}')
    fi

    echo "$P"
}

ensure_peer() {
    PEER=$(find_peer)

    if [ -z "$PEER" ]; then
        log "skip: no peer on $DEV (容器可能还没起来)"
        return 1
    fi

    CUR=$($IP route show table $TBL 2>/dev/null \
          | awk '/^198\.18\.0\.0\/16/ {for(i=1;i<=NF;i++) if($i=="via") print $(i+1)}')

    if [ "$CUR" != "$PEER" ]; then
        $IP route flush table $TBL 2>/dev/null
        $IP route add "$NET" via "$PEER" dev "$DEV" table $TBL 2>/dev/null
        if [ -n "$CUR" ]; then
            log "peer changed: $CUR -> $PEER"
        else
            log "peer: $PEER"
        fi
    fi
    return 0
}

ensure_rules() {
    # 去程：目标为 fake-ip 的包查 23001 表（转到容器）
    $IP rule show 2>/dev/null | grep -q "to $NET lookup $TBL" || {
        $IP rule add to "$NET" lookup $TBL pref 5000 2>/dev/null && log "rule +to $NET"
    }
    # 回程：源地址是 fake-ip 的包（Clash 回包）按 wlan0 的路由表送出
    #       用 table 名而非 IP，手机换 IP 天然兼容
    $IP rule show 2>/dev/null | grep -q "from $NET lookup wlan0" || {
        $IP rule add from "$NET" lookup wlan0 pref 5100 2>/dev/null && log "rule +from $NET"
    }
}

# 记录 wlan0 地址，变化时写日志并在通知栏提醒（蒲公英静态路由需跟着改）
watch_ip() {
    NOW=$($IP -4 addr show wlan0 2>/dev/null \
          | awk '/inet / {sub(/\/.*/,"",$2); print $2; exit}')
    if [ -f /data/local/tmp/fakeip-last-ip ]; then
        OLD=$(cat /data/local/tmp/fakeip-last-ip 2>/dev/null)
        if [ -n "$NOW" ] && [ "$OLD" != "$NOW" ]; then
            log "!! wlan0 IP changed: ${OLD:-none} -> $NOW  (蒲公英静态路由需指向新地址)"
            # 通知栏提醒（失败不影响主流程）
            cmd notification post -S bigtext -t 'Clash 路线' fakeip_ipchg \
                "手机 IP 已变化: ${OLD:-无} -> $NOW
请把蒲公英「静态路由」的下一跳改成 $NOW" >/dev/null 2>&1
        fi
    fi
    [ -n "$NOW" ] && echo "$NOW" > /data/local/tmp/fakeip-last-ip
}

onboard() {
    [ -d /sys/class/net/$DEV ] || return 0
    watch_ip
    ensure_peer && ensure_rules
}

sleep 25
onboard
while true; do
    sleep 30
    onboard
done
