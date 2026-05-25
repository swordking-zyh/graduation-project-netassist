# H3C Comware V7 — NAT 网络地址转换配置指南

## NAT 概述
NAT 将内网私有地址转换为公网地址，实现内网设备访问互联网。主要形式：
- **静态 NAT**：一对一映射，用于服务器发布
- **动态 NAT**：多对多映射，从地址池自动分配
- **PAT/NAPT（地址复用）**：多对一映射，借助端口号区分，最常见

## 配置 ACL 匹配内网地址
所有 NAT 配置的前提是定义需要转换的流量范围：
```
system-view
acl basic 2000
 rule 0 permit source 192.168.0.0 0.0.255.255
quit
```

## Easy IP（接口地址复用 NAT）
最简单的 NAT 方式，直接复用出接口 IP，适用于出口 IP 动态获取的场景：
```
system-view
interface GigabitEthernet1/0/1
 nat outbound 2000
quit
```

## 动态 NAT（地址池）
配置公网地址池，从中动态分配：
```
system-view
nat address-group 1
 address 202.96.1.10 202.96.1.20
quit
interface GigabitEthernet1/0/1
 nat outbound 2000 address-group 1
quit
```

## 静态 NAT（一对一映射）
将内网服务器 192.168.1.100 映射为公网 202.96.1.100：
```
system-view
interface GigabitEthernet1/0/1
 nat static inbound 202.96.1.100 192.168.1.100
quit
```

## NAT Server（端口映射 / 端口转发）
将外部特定端口映射到内部服务器，常用于发布 Web/SSH 等服务：
```
system-view
interface GigabitEthernet1/0/1
 nat server protocol tcp global 202.96.1.10 80 inside 192.168.1.100 8080
 nat server protocol tcp global 202.96.1.10 2222 inside 192.168.1.100 22
quit
```

## 查看 NAT 状态
```
display nat all
display nat session
display nat statistics
display nat address-group
display nat server
```
- `display nat session` 查看当前活跃的 NAT 会话
- `display nat statistics` 查看 NAT 转换统计

## 删除 NAT 配置
```
system-view
interface GigabitEthernet1/0/1
 undo nat outbound 2000
quit
```

## 注意事项
- NAT 配置在出接口上（面向公网的接口）。
- Easy IP 最简单但所有内网流量共享一个 IP，高并发时端口号可能耗尽。
- NAT Server 须确保外网能路由到 global 地址。
- 内网设备需配置默认路由指向 NAT 设备。
- NAT 会改变报文 IP 头，可能影响 IPsec 等需要端到端完整性的协议。
