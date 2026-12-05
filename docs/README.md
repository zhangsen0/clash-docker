# docs 索引

本目录记录 Clash TUN 透明代理 + 多订阅聚合 + 全网自动 DNS/代理的完整方案。

**部署形态**：宝塔面板「容器编排」单一项目 → 1 个容器承载全部功能；宿主机不驻留任何 clash 相关脚本 / cron / systemd / iptables。

| 文件 | 说明 |
|------|------|
| [蒲公英X5路由器配置指南.md](蒲公英X5路由器配置指南.md) | 路由器侧 DNS/静态路由配置（**先看这个**）|
| [最终部署报告.md](最终部署报告.md) | 部署环境、容器清单、端口、节点聚合/测速、故障切换 |
| [运维自愈说明.md](运维自愈说明.md) | 全容器化自愈：DNS 直接监听 53、容器内巡检、宿主机零残留 |
| [设计手册.md](设计手册.md) | 方案设计与选型 |
| [实现手册.md](实现手册.md) | 部署实现步骤 |
| [部署结果报告.md](部署结果报告.md) | 首轮部署结果 |
| [clash-config-tun.yaml](clash-config-tun.yaml) | Clash 主配置（TUN + 4 订阅聚合 + rule 模式 + fallback/url-test）|
| [entrypoint.sh](entrypoint.sh) | 启动脚本：投放配置 + 启动 clash + 容器内 30s 健康巡检 |
| [docker-compose.yaml](docker-compose.yaml) | 容器编排（host 网络 + TUN + dashboard/logs 挂载）|
| [deploy.py](deploy.py) / [deploy_tun.py](deploy_tun.py) | 部署脚本 |

## 容器清单

| 容器 | 编排项目 | 用途 |
|------|----------|------|
| `bb89dbf7d7540eeb270d91abfd580008-clash-1` | `bb89dbf7...` | 本项目全部功能（TUN 代理 / DNS / 聚合 / 面板 / 自巡检）|
| `cloudflared-tunnel` | `86d40dca...` | 既有 Cloudflare 隧道（与本项目无关）|

## 快速访问（把 SERVER_IP 换成服务器对外地址）

- 管理面板：`http://SERVER_IP:9090/ui/`（**必须带尾斜杠**）
- 代理（HTTP/SOCKS 混合）：`SERVER_IP:7890`（认证 admin/admin123）
- DNS：`SERVER_IP:53`（TCP+UDP，fake-ip）
- Clash API：`http://SERVER_IP:9090/`
- 巡检日志：容器内 `/app/config/logs/clash-health.log`（= 宿主机 `./config/logs/`）
