#!/usr/bin/env python3
"""部署TUN模式透明代理 + MetaCubeX Web管理面板"""
import paramiko
import time
import sys

host = "10.168.1.108"
user = "root"
password = "wdwlywzk19980714"

# TUN模式配置 - 透明代理，设备无需手动设置
NEW_CONFIG = """mixed-port: 7890
allow-lan: true
mode: rule
log-level: info
unified-delay: true
tcp-concurrent: true
bind-address: '*'

# ========== TUN模式配置 - 透明代理 ==========
tun:
  enable: true
  stack: system
  auto-route: true
  auto-detect-interface: true
  dns-hijack:
    - tcp://any:53
    - udp://any:53
  device: utun
  mtu: 1500

# ========== 多订阅合并配置 ==========
proxy-providers:
  provider1:
    type: http
    url: "https://proxy.520215.xyz/sub?token=d662b808e0a23961eb81ce8d40647f4d&clash"
    path: ./proxy_provider/p1.yaml
    interval: 3600
    health-check:
      enable: true
      url: https://www.gstatic.com/generate_204
      interval: 300
      timeout: 5000
      lazy: true
      expected-status: 204
    override:
      additional-prefix: "[P1] "
  provider2:
    type: http
    url: "https://cfnext.520215.xyz/a91c387a-5673-4d4c-a6f9-cdb0c366f774/sub"
    path: ./proxy_provider/p2.yaml
    interval: 3600
    health-check:
      enable: true
      url: https://www.gstatic.com/generate_204
      interval: 300
      timeout: 5000
      lazy: true
      expected-status: 204
    override:
      additional-prefix: "[P2] "
  provider3:
    type: http
    url: "https://vpn.520215.xyz/sub?token=7a60af3ee733f400a3c8a9d996752b7d&clash"
    path: ./proxy_provider/p3.yaml
    interval: 3600
    health-check:
      enable: true
      url: https://www.gstatic.com/generate_204
      interval: 300
      timeout: 5000
      lazy: true
      expected-status: 204
    override:
      additional-prefix: "[P3] "
  provider4:
    type: http
    url: "https://dasho.xn--cp3a08l.com/api/v1/pq/aa265a261545bc0ddc1f250728cf13fc"
    path: ./proxy_provider/p4.yaml
    interval: 3600
    health-check:
      enable: true
      url: https://www.gstatic.com/generate_204
      interval: 300
      timeout: 5000
      lazy: true
      expected-status: 204
    override:
      additional-prefix: "[P4] "

# ========== 代理组配置 ==========
proxy-groups:
  - name: PROXY
    type: fallback
    proxies:
      - AUTO-PROXY
      - DIRECT
    url: https://www.gstatic.com/generate_204
    interval: 300
    timeout: 5000
    max-failed-times: 3
    empty-fallback: DIRECT

  - name: AUTO-PROXY
    type: url-test
    use:
      - provider1
      - provider2
      - provider3
      - provider4
    url: https://www.gstatic.com/generate_204
    interval: 300
    tolerance: 50
    lazy: true
    empty-fallback: DIRECT

  - name: SELECT
    type: select
    use:
      - provider1
      - provider2
      - provider3
      - provider4
    proxies:
      - AUTO-PROXY
      - DIRECT

# ========== DNS配置 ==========
dns:
  enable: true
  listen: 0.0.0.0:1053
  enhanced-mode: fake-ip
  fake-ip-range: 198.18.0.1/16
  fake-ip-filter-mode: blacklist
  fake-ip-filter:
    - '*.lan'
    - '*.local'
    - '*.localhost'
    - '*.oraybox.com'
    - 'pgybox.oray.com'
    - '+.oray.com'
  prefer-h3: false
  use-hosts: true
  use-system-hosts: true
  respect-rules: true
  default-nameserver:
    - 223.5.5.5
    - 119.29.29.29
  nameserver:
    - https://doh.pub/dns-query
    - https://dns.alidns.com/dns-query
  fallback:
    - tls://8.8.4.4
    - tls://1.1.1.1
  fallback-filter:
    geoip: true
    geoip-code: CN
    geosite:
      - gfw
    ipcidr:
      - 240.0.0.0/4
      - 0.0.0.0/32
      - 127.0.0.1/32
      - 100.64.0.0/10
    domain:
      - '+.google.com'
      - '+.facebook.com'
      - '+.youtube.com'
  proxy-server-nameserver:
    - https://doh.pub/dns-query
  proxy-server-nameserver-policy:
    '+.520215.xyz': '223.5.5.5'
    '+.xn--cp3a08l.com': '223.5.5.5'

# ========== 路由规则 ==========
rules:
  - DOMAIN-SUFFIX,local,DIRECT
  - DOMAIN-SUFFIX,lan,DIRECT
  - DOMAIN-SUFFIX,localhost,DIRECT
  - IP-CIDR,127.0.0.0/8,DIRECT,no-resolve
  - IP-CIDR,10.0.0.0/8,DIRECT,no-resolve
  - IP-CIDR,172.16.0.0/12,DIRECT,no-resolve
  - IP-CIDR,192.168.0.0/16,DIRECT,no-resolve
  - IP-CIDR,100.64.0.0/10,DIRECT,no-resolve
  - DOMAIN-SUFFIX,oraybox.com,DIRECT
  - DOMAIN-SUFFIX,oray.com,DIRECT
  - GEOIP,CN,DIRECT
  - MATCH,PROXY

# ========== 外部控制API ==========
external-controller: 0.0.0.0:9090
secret: ''

# ========== 认证 ==========
authentication:
  - admin:admin123
skip-auth-prefixes: []
"""

# 更新后的docker-compose.yaml - host网络 + TUN支持
NEW_COMPOSE = """services:
  clash:
    image: hhk0571/clash-for-linux:latest
    network_mode: host
    pid: host
    cap_add:
      - NET_ADMIN
      - NET_RAW
    devices:
      - /dev/net/tun:/dev/net/tun
    environment:
      TZ: Asia/Shanghai
      CLASH_API_SECRET: ${CLASH_API_SECRET:-}
      CLASH_HTTP_PORT: ${CLASH_HTTP_PORT:-0}
      CLASH_SOCKS_PORT: ${CLASH_SOCKS_PORT:-0}
      CLASH_MIXED_PORT: ${CLASH_MIXED_PORT:-7890}
      CLASH_EXTERNAL_CONTROLLER_PORT: ${CLASH_EXTERNAL_CONTROLLER_PORT:-9090}
      CLASH_PROXY_USERNAME: ${CLASH_PROXY_USERNAME:-}
      CLASH_PROXY_PASSWORD: ${CLASH_PROXY_PASSWORD:-}
      CLASH_PROXY_USERS_JSON: ${CLASH_PROXY_USERS_JSON:-}
    volumes:
      - ./config:/app/config
    entrypoint: ["/bin/sh", "/app/config/entrypoint.sh"]
    restart: unless-stopped
    logging:
      driver: "json-file"
      options:
        max-size: "1m"
        max-file: "3"

  metacubexd:
    image: ghcr.io/metacubex/metacubexd:latest
    container_name: metacubexd
    ports:
      - "8881:80"
    restart: unless-stopped
    logging:
      driver: "json-file"
      options:
        max-size: "1m"
        max-file: "3"
"""

# entrypoint脚本 - 保持不变，直接使用自定义配置
ENTRYPOINT_SCRIPT = """#!/bin/sh
mkdir -p /root/.config/clash
cp /app/config/config.yaml /root/.config/clash/config.yaml
exec /usr/local/bin/clash -d /root/.config/clash -ext-ui dashboard
"""


def main():
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(host, port=22, username=user, password=password, timeout=15)

    base = "/www/server/panel/data/compose/bb89dbf7d7540eeb270d91abfd580008"
    sftp = client.open_sftp()

    # 1. 写入TUN模式配置
    print("步骤1: 写入TUN模式配置...")
    with sftp.open(f"{base}/config/config.yaml", 'w') as f:
        f.write(NEW_CONFIG)

    # 2. 写入entrypoint
    print("步骤2: 写入entrypoint脚本...")
    with sftp.open(f"{base}/config/entrypoint.sh", 'w') as f:
        f.write(ENTRYPOINT_SCRIPT)
    sftp.close()

    client.exec_command(f"chmod +x {base}/config/entrypoint.sh")[1].read()

    # 3. 更新docker-compose.yaml - host网络 + TUN + metacubexd
    print("步骤3: 更新docker-compose.yaml (host网络 + TUN + 管理面板)...")
    sftp = client.open_sftp()
    with sftp.open(f"{base}/docker-compose.yaml", 'w') as f:
        f.write(NEW_COMPOSE)
    sftp.close()

    # 4. 停止旧容器
    print("步骤4: 停止旧容器...")
    stdin, stdout, stderr = client.exec_command(
        "docker stop bb89dbf7d7540eeb270d91abfd580008-clash-1 2>/dev/null; "
        "docker rm bb89dbf7d7540eeb270d91abfd580008-clash-1 2>/dev/null; "
        "docker stop metacubexd 2>/dev/null; docker rm metacubexd 2>/dev/null",
        timeout=30)
    stdout.read()

    # 5. 启动新容器
    print("步骤5: 启动新容器 (host网络 + TUN)...")
    stdin, stdout, stderr = client.exec_command(
        f"cd {base} && docker compose up -d", timeout=120)
    out = stdout.read().decode('utf-8', errors='replace')
    err = stderr.read().decode('utf-8', errors='replace')
    if out.strip():
        print(f"  {out.strip()}")
    if err.strip():
        print(f"  [ERR] {err.strip()}")

    print("等待容器启动...")
    time.sleep(15)

    # 6. 检查容器状态
    print("\n步骤6: 检查容器状态...")
    stdin, stdout, stderr = client.exec_command(
        "docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'",
        timeout=10)
    print(stdout.read().decode('utf-8', errors='replace'))

    # 7. 检查日志
    print("步骤7: 检查Clash日志...")
    stdin, stdout, stderr = client.exec_command(
        "docker logs bb89dbf7d7540eeb270d91abfd580008-clash-1 2>&1 | tail -30",
        timeout=10)
    print(stdout.read().decode('utf-8', errors='replace'))

    # 8. 检查TUN接口
    print("步骤8: 检查TUN接口...")
    stdin, stdout, stderr = client.exec_command(
        "docker exec bb89dbf7d7540eeb270d91abfd580008-clash-1 ip link show 2>&1 | grep -i tun",
        timeout=10)
    print(stdout.read().decode('utf-8', errors='replace'))

    # 9. 检查API
    print("步骤9: 检查API...")
    stdin, stdout, stderr = client.exec_command(
        "curl -s http://localhost:9090/version 2>&1 || curl -s http://localhost:9091/version 2>&1",
        timeout=10)
    print(f"  API: {stdout.read().decode('utf-8', errors='replace').strip()}")

    # 10. 检查metacubexd
    print("步骤10: 检查管理面板...")
    stdin, stdout, stderr = client.exec_command(
        "docker ps | grep metacubexd", timeout=10)
    print(stdout.read().decode('utf-8', errors='replace'))

    client.close()
    print("\n部署完成!")


if __name__ == "__main__":
    main()
