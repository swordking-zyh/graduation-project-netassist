# H3C Comware V7 — DHCP 配置指南

## DHCP 服务概述
DHCP 自动为终端分配 IP 地址、子网掩码、网关、DNS 等网络参数。
Comware V7 支持 DHCP Server（自身分配地址）和 DHCP Relay（中继转发请求到远端服务器）。

## 全局启用 DHCP 服务
```
system-view
dhcp enable
quit
```

## 配置 DHCP 地址池（接口方式）
在 VLAN 接口上直接配置 DHCP Server：
```
system-view
interface Vlan-interface10
 ip address 192.168.10.1 255.255.255.0
 dhcp select server
 dhcp server dns-list 8.8.8.8 114.114.114.114
 dhcp server gateway-list 192.168.10.1
 dhcp server expired day 3
quit
```

## 配置 DHCP 全局地址池
适用于需要集中管理的场景：
```
system-view
dhcp server ip-pool vlan10
 network 192.168.10.0 mask 255.255.255.0
 gateway-list 192.168.10.1
 dns-list 8.8.8.8 114.114.114.114
 expired day 7
quit
interface Vlan-interface10
 dhcp select server global-pool vlan10
quit
```

## 排除不分配的地址（地址保留）
将网关、服务器等固定 IP 排除在分配范围之外：
```
system-view
dhcp server ip-pool vlan10
 address range 192.168.10.50 192.168.10.200
 forbidden-ip 192.168.10.1
 forbidden-ip 192.168.10.2 192.168.10.10
quit
```

## 静态地址绑定（MAC-IP 绑定）
为特定终端固定分配 IP：
```
system-view
dhcp server ip-pool vlan10
 static-bind ip-address 192.168.10.100 mask 255.255.255.0 hardware-address 0000-5e00-0001
quit
```

## DHCP Relay 配置
交换机作为中继，将 DHCP 请求转发到远端 DHCP Server：
```
system-view
dhcp enable
interface Vlan-interface20
 ip address 192.168.20.1 255.255.255.0
 dhcp select relay
 dhcp relay server-address 10.0.0.100
quit
```

## 查看 DHCP 状态
```
display dhcp server pool
display dhcp server ip-in-use
display dhcp server statistics
display dhcp relay all
display dhcp server free-ip
```
- `display dhcp server ip-in-use` 查看已分配的 IP 地址与 MAC 对应关系
- `display dhcp server free-ip` 查看地址池中剩余可用 IP 数量
- `display dhcp server statistics` 查看 DHCP 报文收发统计

## 释放与清除租约
```
reset dhcp server ip-in-use all
reset dhcp server statistics
```

## 注意事项
- 启用 DHCP 前须先 `dhcp enable` 全局开启。
- 地址池网段须与接口 IP 在同一子网。
- 静态绑定的 MAC 地址格式为 xxxx-xxxx-xxxx（H3C 格式用连字符分隔）。
- DHCP Relay 场景中，Server 须有到客户端子网的回程路由。
- 租期过短会导致频繁续约，过长会导致地址浪费，一般建议 1–7 天。
