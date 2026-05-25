# H3C Comware V7 — 常见故障排查指南

## 端口不通排查流程
1. 检查物理连接和端口状态：
```
display interface GigabitEthernet1/0/1
```
关注：Physical 状态是否 UP、Protocol 状态是否 UP、是否有 CRC 错误。

2. 检查端口是否被 shutdown：
```
display interface brief | include GigabitEthernet1/0/1
```
如果状态为 ADM（Administratively Down），执行：
```
system-view
interface GigabitEthernet1/0/1
 undo shutdown
quit
```

3. 检查 VLAN 配置是否正确：
```
display vlan
display port trunk
display interface GigabitEthernet1/0/1
```

## VLAN 间不通排查
1. 确认 VLAN 接口已配置 IP 且状态为 UP：
```
display ip interface brief
```
2. 确认终端网关指向正确的 VLAN 接口 IP。
3. 确认路由表有到对端网段的路由：
```
display ip routing-table
```
4. 检查是否有 ACL 阻断流量：
```
display acl all
display packet-filter interface GigabitEthernet1/0/1
```

## Trunk 链路不通排查
1. 两端端口类型须一致（都为 Trunk 或都为 Hybrid）。
2. 两端 PVID 须一致。
3. 两端允许通过的 VLAN 列表须包含目标 VLAN：
```
display port trunk
```

## ping 不通排查
```
ping -c 5 192.168.10.1
display ip routing-table 192.168.10.0
display arp
display mac-address
display acl all
```
逐步排查：路由 → ARP → MAC 表 → ACL 过滤。

## STP 环路排查
出现广播风暴（CPU 高、端口流量暴涨）时：
```
display stp brief
display cpu-usage
display interface brief
```
检查是否有端口处于 Forwarding 且不应该 Forwarding 的状态。

## 配置未保存排查
修改配置后设备重启丢失：
```
display current-configuration diff
```
如果有差异说明未保存，执行：
```
save
```

## DHCP 分配失败排查
```
display dhcp server statistics
display dhcp server ip-in-use
display dhcp server free-ip
display interface Vlan-interface10
```
检查：地址池是否有空余 IP、VLAN 接口是否 UP、DHCP 服务是否启用。

## SSH 无法登录排查
```
display ssh server status
display local-user
display line vty 0 4
```
检查：SSH 服务是否启用、用户是否存在、密码是否正确、VTY 认证方式是否为 scheme。

## 链路聚合不生效排查
```
display link-aggregation summary
display link-aggregation verbose Bridge-Aggregation1
display interface GigabitEthernet1/0/1
display interface GigabitEthernet1/0/2
```
检查：成员端口速率是否一致、双工是否一致、LACP 模式两端是否匹配。

## 常用诊断组合命令
快速全面检查设备状态：
```
display version
display cpu-usage
display memory
display interface brief
display ip routing-table statistics
display logbuffer summary
```

## 注意事项
- 排查问题时优先使用 `display` 命令收集信息，避免盲目修改配置。
- `display logbuffer` 可查看近期日志，定位故障发生时间和原因。
- `display interface` 的计数器在重启或 `reset counters` 后清零。
- 复杂问题建议从物理层→数据链路层→网络层→应用层逐层排查。
