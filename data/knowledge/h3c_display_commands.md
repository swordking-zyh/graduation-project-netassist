# H3C Comware V7 — 常用 display 查询命令完整手册

## 设备基本信息
```
display version
display device
display clock
display cpu-usage
display memory
display environment
display power
display fan
```
- `display version` 查看设备型号、软件版本、正常运行时间（Uptime）
- `display cpu-usage` 查看 CPU 使用率（5s/1min/5min 三个维度）
- `display memory` 查看内存使用率

## VLAN 查看
```
display vlan
display vlan brief
display vlan 10
display vlan all
```
- `display vlan` 列出所有已创建 VLAN 及其端口成员
- `display vlan brief` 以简表形式展示 VLAN 概要
- `display vlan 10` 查看指定 VLAN 详情

## 接口状态与 IP
```
display interface brief
display interface GigabitEthernet1/0/1
display ip interface brief
display ip interface Vlan-interface10
display interface Vlan-interface10
```
- `display interface brief` 快速列出所有物理/逻辑接口的 UP/DOWN 状态与速率
- `display ip interface brief` 列出所有配有 IP 的接口地址与协议状态
- `display interface GigabitEthernet1/0/1` 查看单接口计数器、错误帧等详细统计

## 端口 VLAN 归属
```
display port trunk
display port hybrid
display port access
```

## 路由表
```
display ip routing-table
display ip routing-table protocol static
display ip routing-table 10.2.0.0
display ip routing-table verbose
display ip routing-table statistics
```
- 路由表展示「目的/掩码、协议、优先级、Metric、下一跳、出接口」
- `protocol static` 仅过滤显示静态路由
- `statistics` 展示各协议路由条数

## ACL 查看
```
display acl all
display acl 3000
display packet-filter interface GigabitEthernet1/0/1
```
- `display acl all` 列出所有 ACL 及其规则
- `display acl 3000` 查看指定编号的规则详情（匹配计数）
- `display packet-filter` 查看接口上已应用的 ACL

## ARP 表
```
display arp
display arp interface Vlan-interface10
display arp statistics
display arp count
```
- ARP 表展示 IP ↔ MAC 映射关系和学习来源

## MAC 地址表
```
display mac-address
display mac-address vlan 10
display mac-address interface GigabitEthernet1/0/1
display mac-address count
display mac-address aging-time
```

## LLDP 邻居
```
display lldp neighbor-information brief
display lldp neighbor-information interface GigabitEthernet1/0/48
```
- 列出与本设备直连的邻居设备名称、端口、管理地址

## 生成树 STP
```
display stp
display stp brief
display stp interface GigabitEthernet1/0/48
display stp root
display stp region-configuration
```

## 链路聚合
```
display link-aggregation summary
display link-aggregation verbose Bridge-Aggregation1
```

## DHCP
```
display dhcp server pool
display dhcp server ip-in-use
display dhcp server free-ip
display dhcp server statistics
display dhcp relay all
```

## 端口安全
```
display port-security
display port-security interface GigabitEthernet1/0/1
display port-security mac-address security
```

## NTP 时间同步
```
display ntp-service status
display ntp-service sessions
```

## SNMP
```
display snmp-agent community
display snmp-agent sys-info
display snmp-agent statistics
```

## 日志与告警
```
display logbuffer
display logbuffer summary
display trapbuffer
```

## 用户与会话
```
display users
display local-user
display line
```

## 配置查看
```
display current-configuration
display saved-configuration
display current-configuration interface GigabitEthernet1/0/1
display current-configuration | include vlan
display startup
```
- `display current-configuration` 输出运行配置全文（可能很长）
- `| include` 管道过滤可按关键字截取输出

## 网络诊断
```
ping 192.168.10.1
tracert 10.2.0.1
ping -c 5 -t 2 192.168.10.1
display ip statistics
display tcp statistics
display udp statistics
```
- `ping -c 5 -t 2` 发送 5 个包，超时 2 秒

## 注意事项
- `display` 命令均为只读查询，不影响设备运行状态，可随时执行。
- 输出可能分页显示（`---- More ----`），自动化场景建议 `screen-length disable` 或 Netmiko 自动处理。
- `display current-configuration` 输出量大，建议结合 `| include` 或 `| begin` 管道过滤。
- `display interface` 计数器可用于排查丢包、错包、CRC 错误等物理层故障。
