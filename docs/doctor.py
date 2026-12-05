# -*- coding: utf-8 -*-
"""全链路一键诊断：定位断点在蒲公英 / Android / 容器 / Clash / 节点 哪一环"""
import paramiko, socket, struct, random, time, subprocess, sys

HOST, USER, PWD = '10.168.1.108', 'root', 'wdwlywzk19980714'
CID = 'bb89dbf7d7540eeb270d91abfd580008-clash-1'
ADB = r'C:\Users\zhangsen\tools\platform-tools\adb.exe'

OK, BAD, WARN = '[OK]', '[!!]', '[??]'

def dns(name, server):
    tid = random.randint(0, 65535)
    pkt = struct.pack('>HHHHHH', tid, 0x0100, 1, 0, 0, 0)
    for p in name.split('.'):
        pkt += bytes([len(p)]) + p.encode()
    pkt += b'\x00' + struct.pack('>HH', 1, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(5)
    s.sendto(pkt, (server, 53))
    d, _ = s.recvfrom(2048)
    s.close()
    r = [socket.inet_ntoa(d[j:j+4]) for j in range(len(d) - 3)
         if d[j] == 198 and d[j+1] == 18]
    return r[0] if r else None

def tcp(ip, port=443, to=8):
    s = socket.socket()
    s.settimeout(to)
    t0 = time.time()
    try:
        s.connect((ip, port))
        return True, time.time() - t0
    except Exception:
        return False, time.time() - t0
    finally:
        s.close()

def adb_sh(cmd, t=45):
    try:
        p = subprocess.run([ADB, 'shell', cmd], capture_output=True,
                           encoding='utf-8', errors='replace', timeout=t)
        return ((p.stdout or '') + (p.stderr or '')).strip()
    except Exception:
        return ''

def main():
    issues = []

    # ---------- 1. Android 侧 ----------
    print('=== 1. 手机（Android）===')
    import re
    raw = adb_sh('su -c "ip -4 -o addr show wlan0"')
    m = re.search(r'inet\s+(\d+\.\d+\.\d+\.\d+)', raw)
    wlan = m.group(1) if m else ''
    print('  wlan0 IP        : %s' % (wlan or '(读不到)'))

    tbl = adb_sh('su -c "ip route show table 23001"')
    print('  fake-ip 路由    : %s' % (tbl or '(空)'))
    if '198.18.0.0/16' not in tbl:
        issues.append('Android 缺 198.18.0.0/16 的路由（脚本没跑起来？）')

    rules = adb_sh('su -c "ip rule show"')
    has_to = 'to 198.18.0.0/16 lookup 23001' in rules
    has_from = 'from 198.18.0.0/16 lookup wlan0' in rules
    print('  去程规则        : %s' % ('有' if has_to else '缺失'))
    print('  回程规则        : %s' % ('有' if has_from else '缺失'))
    if not has_to or not has_from:
        issues.append('Android ip rule 不全（去程或回程缺失）')

    peer = ''
    for line in tbl.split('\n'):
        if 'via' in line:
            peer = line.split('via')[1].split()[0]
            break
    print('  容器地址(via)   : %s' % (peer or '(未知)'))

    # ---------- 2. 容器 ----------
    print('\n=== 2. 容器 ===')
    c = paramiko.SSHClient()
    c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        c.connect(HOST, 22, USER, PWD, timeout=12)
    except Exception as e:
        print('  SSH 连不上: %s' % e)
        print('\n结论：服务器不可达，先查手机是否在线/SSH 是否正常')
        return

    def sh(cmd, t=60):
        _, o, e = c.exec_command(cmd, timeout=t)
        return (o.read().decode('utf-8', 'replace') +
                e.read().decode('utf-8', 'replace')).strip()

    st = sh('docker ps --filter name=%s --format "{{.Status}}"' % CID)
    print('  容器状态        : %s' % (st or '(未运行)'))
    if 'Up' not in st:
        issues.append('Clash 容器没在跑')

    utun = sh('ip -4 addr show utun 2>/dev/null | grep inet')
    print('  TUN 网卡        : %s' % (utun or '(无)'))
    if not utun:
        issues.append('TUN 网卡不存在（Clash 没启用 TUN）')

    tun_route = sh('ip route show table 2022 | grep "198.18.0.0/16"')
    tun_fwd = sh('ip route get 198.18.0.6 iif eth0 from 10.168.1.101 2>/dev/null | head -1')
    print('  TUN 路由        : %s' % (tun_route or '(table 2022 里没有 198.18.0.0/16)'))
    print('  LAN 入包路径    : %s' % (tun_fwd or '(未知)'))
    if '198.18.0.0/16' not in tun_route:
        issues.append('table 2022 缺 198.18.0.0/16（检查 tun.route-address）')

    # ---------- 3. Clash ----------
    print('\n=== 3. Clash ===')
    ver = sh('curl -s --max-time 5 http://127.0.0.1:9090/version')
    print('  API             : %s' % (ver[:60] if ver else '(无响应)'))

    lis = sh('ss -ltnp 2>/dev/null | grep -E ":53 |:7890 |:9090 " | awk \'{print $4}\' | sort -u | tr "\\n" " "')
    print('  监听端口        : %s' % (lis or '(未知)'))

    out = sh('curl -x http://admin:admin123@127.0.0.1:7890 -s -o /dev/null '
             '-w "%{http_code}" --max-time 25 https://www.gstatic.com/generate_204')
    print('  代理出口测试    : %s' % (out or '超时'))
    if out != '204':
        issues.append('代理出口异常（节点挂了或订阅过期，跑 clash-subs update）')

    # ---------- 4. 客户端链路 ----------
    print('\n=== 4. 从这台电脑实测 ===')
    for dom in ['www.baidu.com', 'www.google.com']:
        try:
            ip = dns(dom, HOST)
        except Exception:
            ip = None
        if not ip:
            print('  %-16s DNS 失败' % dom)
            issues.append('DNS 查不到 fake-ip（蒲公英 DNS 没指向 %s，或 53 端口不通）' % HOST)
            continue
        ok, el = tcp(ip)
        print('  %-16s %-12s %s' % (dom, ip, ('通 %.2fs' % el) if ok else '不通'))
        if not ok:
            issues.append('%s 不通（链路断在 Android 回程或容器转发）' % dom)

    c.close()

    # ---------- 结论 ----------
    print('\n' + '=' * 50)
    if not issues:
        print('全链路正常。')
    else:
        print('发现 %d 个问题：' % len(issues))
        for i, x in enumerate(issues, 1):
            print('  %d. %s' % (i, x))
        print('\n提示：手机 IP 变了的话，把蒲公英静态路由下一跳改成上面显示的 wlan0 IP。')

main()
