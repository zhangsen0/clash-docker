# docs 索引

本目录记录 **蒲公英 X5 → 手机 Android → Linux Deploy 容器（Clash TUN）→ 代理节点** 的完整方案：
全网设备零配置自动代理、fake-ip 自动 DNS、订阅 2 天自动更新。

**部署形态**：宝塔面板「容器编排」单一项目 → 1 个容器承载全部功能；服务端宿主机不驻留任何 clash 相关脚本 / cron / systemd / iptables。
**手机侧**：仅 1 个 KernelSU `service.d` 脚本负责 fake-ip 策略路由（Android 层必须，Docker 里够不到）。

| 文件 | 说明 |
|------|------|
| [蒲公英X5路由器配置指南.md](蒲公英X5路由器配置指南.md) | 路由器侧 DNS / 静态路由 / 端口映射配置，**先看这个** |
| [最终部署报告.md](最终部署报告.md) | 部署环境、三层拓扑、6 条关键结论（踩坑）、端口、节点聚合、故障切换 |
| [运维自愈说明.md](运维自愈说明.md) | 服务端零残留、容器内巡检、手机侧 30s 自愈、订阅 2 天 + 手动更新 |
| [clash-config-tun.yaml](clash-config-tun.yaml) | 线上主配置副本（TUN + 4 订阅聚合 + rule 模式），**订阅 URL 已脱敏** |
| [entrypoint.sh](entrypoint.sh) | 启动脚本：投放配置 + 启动 clash + 容器内 30s 健康巡检 |
| [docker-compose.yaml](docker-compose.yaml) | 容器编排（host 网络 + TUN + dashboard/logs 挂载）|
| [android/10-fakeip-route.sh](android/10-fakeip-route.sh) | 手机侧 fake-ip 策略路由（开机自启 + 30s 自愈，**不写死 IP**）|
| [clash-subs.sh](clash-subs.sh) | 订阅管理工具：`list` / `update` / `update p1` |
| [doctor.py](doctor.py) | 全链路一键诊断（adb + ssh 逐环检查 5 个环节）|
| [deploy.py](deploy.py) / [deploy_tun.py](deploy_tun.py) | 服务端部署脚本 |

> `clash-config-tun.yaml` 中 4 个 provider 的 URL 已替换为 `<你的订阅tokenN>` 占位符，
> 直接使用前需填回自己的订阅地址（原文件含真实 token，因仓库公开所以脱敏）。

## 容器清单

| 容器 | 编排项目 | 用途 |
|------|----------|------|
| `bb89dbf7d7540eeb270d91abfd580008-clash-1` | `bb89dbf7...` | 本项目全部功能（TUN 代理 / DNS / 聚合 / 面板 / 自巡检）|
| `cloudflared-tunnel` | `86d40dca...` | 既有 Cloudflare 隧道（与本项目无关）|

## 快速访问（把 SERVER_IP 换成手机在局域网里的地址，当前为 10.168.1.108）

- 管理面板：`http://SERVER_IP:9090/ui/`（**必须带尾斜杠**）
- 代理（HTTP/SOCKS 混合）：`SERVER_IP:7890`（认证 admin/admin123）
- DNS：`SERVER_IP:53`（TCP+UDP，fake-ip）
- Clash API：`http://SERVER_IP:9090/`
- 巡检日志：容器内 `/app/config/logs/clash-health.log`（= 宿主机 `./config/logs/`）
- 手机路由日志：`/data/local/tmp/fakeip-route.log`

## 常用命令

```bash
# 全链路诊断（Windows 本机，需 adb + ssh 可达手机）
python doctor.py

# 订阅
clash-subs            # 更新全部
clash-subs list       # 查看状态与节点数

# 服务端校验
ip route show table 2022                    # 198.18.0.0/16 via 198.18.0.2 dev utun
ip route get 198.18.0.6 iif eth0 from 10.168.1.101   # → table 2022 即 LAN 入包正常
```
