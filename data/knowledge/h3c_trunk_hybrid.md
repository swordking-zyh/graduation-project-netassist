# H3C Comware V7 — Trunk、Hybrid 与 Access 端口配置完整指南

## 端口链路类型概述
Comware V7 物理端口支持三种二层链路类型：
- **Access**：只能属于一个 VLAN，收发帧均不带 Tag。适用于终端接入。
- **Trunk**：允许多个 VLAN Tag 帧通过，常用于交换机间级联。需指定允许通过的 VLAN 列表。
- **Hybrid**：功能最灵活，可按 VLAN 选择是否剥除 Tag，兼容 Access 与 Trunk 场景。

## 配置 Trunk 端口
将 GigabitEthernet1/0/48 配为 Trunk 口，允许 VLAN 10、20、30 通过，同时设置 PVID（Native VLAN）：
```
system-view
interface GigabitEthernet1/0/48
 port link-type trunk
 port trunk permit vlan 10 20 30
 port trunk pvid vlan 1
quit
```

## 允许所有 VLAN 通过
在实验环境或核心汇聚链路中可允许全部 VLAN：
```
system-view
interface GigabitEthernet1/0/48
 port link-type trunk
 port trunk permit vlan all
quit
```

## Trunk 移除某些 VLAN
```
system-view
interface GigabitEthernet1/0/48
 undo port trunk permit vlan 20
quit
```

## Hybrid 端口配置示例
Hybrid 模式下可分别指定 Tagged 与 Untagged VLAN：
```
system-view
interface GigabitEthernet1/0/2
 port link-type hybrid
 port hybrid vlan 10 untagged
 port hybrid vlan 20 30 tagged
quit
```

## Hybrid 典型应用场景
不同 VLAN 的终端共享同一上行链路到服务器（服务器不感知 VLAN Tag）：
- 端口连接用户 PC：`port link-type hybrid` + `port hybrid vlan XX untagged`
- 端口连接服务器：`port link-type hybrid` + `port hybrid vlan 10 20 30 untagged`

## Access 端口
```
system-view
interface GigabitEthernet1/0/1
 port link-type access
 port access vlan 10
quit
```

## 切换端口类型
切换前须移除已有 VLAN 配置，否则会报错：
```
system-view
interface GigabitEthernet1/0/1
 undo port trunk permit vlan all
 port link-type access
 port access vlan 10
quit
```

## 查看端口类型与 VLAN 归属
```
display interface GigabitEthernet1/0/48
display port trunk
display port hybrid
display port access
display vlan
```

## Access、Trunk、Hybrid 对比

| 特性         | Access       | Trunk              | Hybrid                  |
|------------|--------------|--------------------|-----------------------|
| 所属 VLAN    | 仅 1 个        | PVID + 允许列表        | PVID + Tagged/Untagged |
| 发送帧处理    | 去除 Tag       | PVID 帧去 Tag，其余带 Tag | 按配置选择去/带 Tag         |
| 典型场景      | 连接 PC        | 交换机级联              | 灵活混合场景              |

## 注意事项
- 修改链路类型前，端口不能有与当前类型冲突的 VLAN 配置，否则需先 `undo` 已有设置。
- Trunk 的 PVID 决定未打标签帧归属哪个 VLAN；与对端设备 PVID 不一致会导致 VLAN 不通。
- 端口类型一旦设定，切换到另一类型时原有 VLAN 配置会自动清除。
- Hybrid 虽灵活但配置复杂，实际使用中以 Access + Trunk 组合为主。
- 同一端口不能同时为 Trunk 和 Access，三者互斥。
