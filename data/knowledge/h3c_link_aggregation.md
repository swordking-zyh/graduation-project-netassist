# H3C Comware V7 — 链路聚合与端口镜像配置指南

## 链路聚合概述
链路聚合（Link Aggregation / Eth-Trunk）将多条物理链路捆绑成一条逻辑链路，实现：
- 带宽倍增（多条链路负载均衡）
- 冗余备份（单链路故障不中断业务）

H3C 支持两种聚合模式：
- **静态聚合**：手动指定成员端口，无 LACP 协商
- **动态聚合（LACP）**：通过 LACP 协议自动协商，推荐使用

## 创建静态聚合组
```
system-view
interface Bridge-Aggregation1
 description To-Core-Switch
 link-aggregation mode static
quit
interface GigabitEthernet1/0/1
 port link-aggregation group 1
quit
interface GigabitEthernet1/0/2
 port link-aggregation group 1
quit
```

## 创建动态聚合组（LACP）
```
system-view
interface Bridge-Aggregation1
 description To-Core-Switch
 link-aggregation mode dynamic
quit
interface GigabitEthernet1/0/1
 port link-aggregation group 1
quit
interface GigabitEthernet1/0/2
 port link-aggregation group 1
quit
```

## 聚合口配置 VLAN（Trunk）
聚合口也是逻辑端口，可像普通端口一样配置 VLAN：
```
system-view
interface Bridge-Aggregation1
 port link-type trunk
 port trunk permit vlan 10 20 30
quit
```

## 配置负载均衡方式
```
system-view
link-aggregation load-sharing mode destination-mac source-mac
quit
```
常用负载均衡算法：
- `destination-mac source-mac`：基于源和目的 MAC
- `destination-ip source-ip`：基于源和目的 IP
- `destination-port source-port`：基于源和目的端口号

## 删除聚合组成员
```
system-view
interface GigabitEthernet1/0/2
 undo port link-aggregation group 1
quit
```

## 删除聚合组
须先移除所有成员端口：
```
system-view
undo interface Bridge-Aggregation1
quit
```

## 查看聚合状态
```
display link-aggregation summary
display link-aggregation verbose
display link-aggregation verbose Bridge-Aggregation1
display interface Bridge-Aggregation1
```

---

# 端口镜像（Port Mirroring）

## 端口镜像概述
将指定端口的流量复制一份到监控端口，供网络分析仪或 IDS 抓包分析，不影响原始流量。

## 本地端口镜像配置
创建镜像组，指定源端口和监控端口：
```
system-view
mirroring-group 1 local
mirroring-group 1 mirroring-port GigabitEthernet1/0/1 both
mirroring-group 1 monitor-port GigabitEthernet1/0/24
quit
```
- `both` 表示同时镜像入向和出向流量
- 可改为 `inbound` 或 `outbound` 只镜像单方向

## 多源端口镜像
一个镜像组可以包含多个源端口：
```
system-view
mirroring-group 1 mirroring-port GigabitEthernet1/0/2 both
mirroring-group 1 mirroring-port GigabitEthernet1/0/3 inbound
quit
```

## 删除镜像组
```
system-view
undo mirroring-group 1
quit
```

## 查看镜像配置
```
display mirroring-group all
display mirroring-group 1
```

## 注意事项
- 聚合组内的端口物理参数（速率、双工）须一致。
- 成员端口不能单独配置 VLAN，须在聚合口上统一配置。
- 动态聚合要求两端设备都启用 LACP。
- 监控端口不应承载生产流量，应为独立端口专用于分析。
- 大流量场景下镜像可能导致监控端口过载丢包。
