#!/bin/sh
mkdir -p /root/.config/clash
cp /app/config/config.yaml /root/.config/clash/config.yaml
exec /usr/local/bin/clash -d /root/.config/clash -ext-ui dashboard
