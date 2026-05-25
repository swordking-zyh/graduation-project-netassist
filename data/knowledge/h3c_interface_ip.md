# H3C Comware V7 — 接口与 IP 地址配置完整指南

## VLAN 接口（SVI）配置 IP
先确保 VLAN 已创建，再配置 VLAN 接口地址作为该网段网关。
```
system-view
vlan 10
quit
interface Vlan-interface10
 ip address 192.168.10.1 255.255.255.0
quit
```

## 配置从 IP 地址（Secondary IP）
一个接口可配置多个 IP 地址，实现同一接口挂载多个子网。
```
system-view
interface Vlan-interface10
 ip address 192.168.10.1 255.255.255.0
 ip address 172.16.10.1 255.255.255.0 sub
quit
```

## 物理三层口配置 IP
将二层口切换为三层路由口后配置 IP。
```
system-view
interface GigabitEthernet1/0/1
 port link-mode route
 ip address 10.0.0.1 255.255.255.252
quit
```

## Loopback 接口
Loopback 接口始终 UP，常用于管理地址、路由器 ID 等。
```
system-view
interface LoopBack0
 ip address 10.255.255.1 255.255.255.255
quit
```

## 接口描述信息
为接口添加描述，便于运维识别用途。
```
system-view
interface GigabitEthernet1/0/1
 description To-Server-Rack-A01
quit
```

## 关闭与开启接口
```
system-view
interface GigabitEthernet1/0/1
 shutdown
quit
```
恢复：
```
system-view
interface GigabitEthernet1/0/1
 undo shutdown
quit
```

## 修改接口速率与双工
```
system-view
interface GigabitEthernet1/0/1
 speed 100
 duplex full
quit
```
恢复自协商：
```
system-view
interface GigabitEthernet1/0/1
 speed auto
 duplex auto
quit
```

## 删除接口 IP 地址
```
system-view
interface Vlan-interface10
 undo ip address 192.168.10.1 255.255.255.0
quit
```

## 查看 IP 与接口状态
```
display ip interface brief
display interface brief
display interface Vlan-interface10
display interface GigabitEthernet1/0/1
display ip interface Vlan-interface10
```
- `display ip interface brief` 列出所有配有 IP 的接口地址与协议状态
- `display interface brief` 快速列出所有物理/逻辑接口的 UP/DOWN 状态与速率
- `display interface GigabitEthernet1/0/1` 查看单个接口的详细计数器信息

## 注意事项
- 掩码需与网络规划一致，同网段多地址注意冲突。
- 切换 `port link-mode route` 会清除该端口所有二层配置。
- Loopback 接口掩码通常使用 /32（255.255.255.255）。
- 物理接口 shutdown 后所有经过该接口的流量都会中断。
- Vlan-interface 状态取决于 VLAN 内至少有一个 UP 的物理端口。
