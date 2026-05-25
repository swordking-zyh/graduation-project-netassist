# H3C Comware V7 — VLAN 配置完整指南

## 创建单个 VLAN 并命名
```
system-view
vlan 10
 name office-vlan10
 description Office floor 3
quit
```

## 批量创建 VLAN
一次创建多个 VLAN，适用于初始化部署。
```
system-view
vlan 10 to 50
quit
```
也可非连续创建：
```
system-view
vlan 10 20 30 100 200
quit
```

## 删除 VLAN
删除前须确保已将端口从该 VLAN 移除，否则端口将回到默认 VLAN 1。
```
system-view
undo vlan 10
quit
```

## 将 Access 端口加入 VLAN
Access 端口只能属于一个 VLAN，收发帧均不带 802.1Q Tag，适用于终端接入。
```
system-view
interface GigabitEthernet1/0/1
 port link-type access
 port access vlan 10
quit
```

## 批量配置端口加入同一 VLAN
使用 interface range 同时配置多个连续端口。
```
system-view
interface range GigabitEthernet1/0/1 to GigabitEthernet1/0/8
 port link-type access
 port access vlan 10
quit
```

## 将端口从 VLAN 中移除
```
system-view
interface GigabitEthernet1/0/1
 undo port access vlan
quit
```

## Trunk 端口允许 VLAN 通过
Trunk 端口用于交换机间级联，允许多个 VLAN 的带 Tag 帧通过。
```
system-view
interface GigabitEthernet1/0/48
 port link-type trunk
 port trunk permit vlan 10 20 30
quit
```

## Trunk 允许所有 VLAN
实验或核心汇聚链路场景：
```
system-view
interface GigabitEthernet1/0/48
 port link-type trunk
 port trunk permit vlan all
quit
```

## 修改 Trunk 端口的 PVID（Native VLAN）
PVID 决定未打 Tag 帧归属的 VLAN，两端设备需保持一致。
```
system-view
interface GigabitEthernet1/0/48
 port trunk pvid vlan 10
quit
```

## Management VLAN 配置
为带外管理配置独立 VLAN，使管理流量与业务流量隔离。
```
system-view
vlan 999
 name management
quit
interface Vlan-interface999
 ip address 10.255.0.1 255.255.255.0
quit
```

## 查看 VLAN 信息
```
display vlan
display vlan brief
display vlan 10
display vlan all
display interface Vlan-interface10
```
- `display vlan` 列出所有已创建 VLAN 及其端口成员
- `display vlan brief` 以简表形式展示 VLAN 概要
- `display vlan 10` 查看指定 VLAN 详细信息，包括端口列表和状态

## 查看端口 VLAN 归属
```
display port trunk
display port access
display interface GigabitEthernet1/0/1
```

## 注意事项
- VLAN 1 是系统默认 VLAN，无法删除；所有端口默认属于 VLAN 1。
- 不同机型接口命名可能为 Ten-GigabitEthernet 或 FortyGigE。
- 修改端口链路类型前须先 `undo` 已有 VLAN 配置，否则会报错。
- Access 口只能加入一个 VLAN；Trunk 口可允许多个 VLAN 通过。
- 批量端口可使用 `interface range` 语法，提高配置效率。
- 生产环境请以对应版本《命令参考》为准。
