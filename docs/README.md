# docs 索引

本目录记录 Clash TUN 透明代理 + 多订阅聚合 + 全网自动 DNS/代理的完整方案。

| 文件 | 说明 |
|------|------|
| [蒲公英X5路由器配置指南.md](蒲公英X5路由器配置指南.md) | 路由器侧 DNS/静态路由配置（**先看这个**）|
| [最终部署报告.md](最终部署报告.md) | 部署环境、架构、节点聚合/测速、故障切换总览 |
| [运维自愈说明.md](运维自愈说明.md) | DNS 53→1053 重定向、健康检查、自愈、无写死 IP |
| [设计手册.md](设计手册.md) | 方案设计与选型 |
| [实现手册.md](实现手册.md) | 部署实现步骤 |
| [部署结果报告.md](部署结果报告.md) | 首轮部署结果 |
| [clash-config-tun.yaml](clash-config-tun.yaml) | Clash 主配置（TUN + 4 订阅聚合 + fallback/url-test）|
| [entrypoint.sh](entrypoint.sh) | 自定义启动脚本（-ext-ui dashboard 提供面板）|
| [docker-compose.yaml](docker-compose.yaml) | 容器编排（host 网络 + TUN）|
| [deploy.py](deploy.py) / [deploy_tun.py](deploy_tun.py) | 部署脚本 |

## 快速访问（把 SERVER_IP 换成服务器对外地址）

- 管理面板：`http://SERVER_IP:9090/ui/`
- 代理（HTTP/SOCKS 混合）：`SERVER_IP:7890`
- DNS：`SERVER_IP:53` 或 `SERVER_IP:1053`
- Clash API：`http://SERVER_IP:9090/`
