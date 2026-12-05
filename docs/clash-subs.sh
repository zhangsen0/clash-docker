#!/bin/sh
# ============================================================
# clash-subs —— 查看 / 手动更新 Clash 订阅
#
# 用法：
#   clash-subs            更新全部订阅（默认）
#   clash-subs list       查看各订阅当前状态
#   clash-subs update     更新全部
#   clash-subs update p1  只更新 provider1
#
# 自动更新：Clash 内置定时器，每 2 天（172800 秒）拉一次
# ============================================================

API=http://127.0.0.1:9090
PROVIDERS="provider1 provider2 provider3 provider4"

show_list() {
    echo "订阅状态："
    for p in $PROVIDERS; do
        curl -s --max-time 8 "$API/providers/proxies/$p" 2>/dev/null \
            | sed -n 's/.*"updatedAt":"\([^"]*\)".*/  '"$p"'  最后更新: \1/p' \
            | head -1
    done
    echo ""
    echo "节点数："
    for p in $PROVIDERS; do
        N=$(curl -s --max-time 8 "$API/providers/proxies/$p" 2>/dev/null \
            | grep -o '"name":"[^"]*"' | wc -l)
        echo "  $p  ${N} 个"
    done
}

update_one() {
    printf "更新 %-10s ... " "$1"
    CODE=$(curl -s -o /dev/null -w '%{http_code}' -X PUT --max-time 90 \
           "$API/providers/proxies/$1" 2>/dev/null)
    if [ "$CODE" = "204" ] || [ "$CODE" = "200" ]; then
        echo "OK"
    else
        echo "失败 (HTTP $CODE)"
    fi
}

case "$1" in
    list|ls|status)
        show_list
        ;;
    update|up)
        if [ -n "$2" ]; then
            # 支持简写 p1 / p2 -> provider1 / provider2
            case "$2" in
                p[1-4]) update_one "provider$(echo "$2" | tr -d 'p')" ;;
                *)      update_one "$2" ;;
            esac
        else
            for p in $PROVIDERS; do update_one "$p"; done
            echo ""
            echo "已刷新。到面板看节点：http://$(hostname -I 2>/dev/null | awk '{print $1}'):9090/ui/"
        fi
        ;;
    *)
        echo "用法: clash-subs [list|update [providerN]]"
        echo "  clash-subs list        查看订阅状态"
        echo "  clash-subs update      更新全部订阅"
        echo "  clash-subs update p1   只更新某一个"
        ;;
esac
