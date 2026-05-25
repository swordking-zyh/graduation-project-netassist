# H3C Comware V7 — STP/RSTP/MSTP 生成树配置指南

## 生成树协议概述
生成树协议用于消除二层环路，防止广播风暴。Comware V7 支持三种模式：
- **STP**：标准生成树（IEEE 802.1D），收敛慢（30–50 秒）
- **RSTP**：快速生成树（IEEE 802.1W），收敛快（1–2 秒）
- **MSTP**：多实例生成树（IEEE 802.1s），支持按 VLAN 分组负载均衡

## 全局启用 STP 并选择模式
```
system-view
stp global enable
stp mode rstp
quit
```
切换为 MSTP：
```
system-view
stp mode mstp
quit
```

## 配置根桥（Root Bridge）
将本设备设为根桥（优先级最小的成为根桥，默认 32768）：
```
system-view
stp priority 0
quit
```
设为备份根桥：
```
system-view
stp priority 4096
quit
```

## 配置端口 STP 属性
指定端口为边缘端口（连接终端，跳过转发延迟直接进入 Forwarding 状态）：
```
system-view
interface GigabitEthernet1/0/1
 stp edged-port enable
quit
```

## BPDU 保护（Edge Port Protection）
防止边缘端口收到 BPDU 后转变为非边缘端口，避免环路攻击。
```
system-view
stp bpdu-protection
quit
```

## 根保护（Root Protection）
防止非预期设备成为根桥（在指定端口上启用）。
```
system-view
interface GigabitEthernet1/0/48
 stp root-protection
quit
```

## 环路保护（Loop Protection）
在根端口或 Alternate 端口上启用，防止因链路单向失效导致环路。
```
system-view
interface GigabitEthernet1/0/48
 stp loop-protection
quit
```

## 配置端口路径开销
手动设置端口 STP 路径开销（值越小优先级越高）：
```
system-view
interface GigabitEthernet1/0/1
 stp cost 20000
quit
```

## 配置端口优先级
端口优先级默认为 128，值越小越优先被选为根端口。
```
system-view
interface GigabitEthernet1/0/1
 stp port priority 32
quit
```

## MSTP 实例配置
将 VLAN 映射到不同 MSTP 实例，实现负载均衡：
```
system-view
stp region-configuration
 region-name campus
 revision-level 1
 instance 1 vlan 10 20 30
 instance 2 vlan 40 50 60
 active region-configuration
quit
```
为不同实例指定不同根桥：
```
system-view
stp instance 1 priority 0
stp instance 2 priority 4096
quit
```

## 在指定接口关闭 STP
```
system-view
interface GigabitEthernet1/0/1
 stp disable
quit
```

## 查看 STP 状态
```
display stp
display stp brief
display stp interface GigabitEthernet1/0/48
display stp region-configuration
display stp root
```
- `display stp brief` 快速查看各端口角色（Root/Designated/Alternate）与状态
- `display stp root` 查看当前根桥信息

## 注意事项
- 全网 STP 模式须保持一致（STP/RSTP/MSTP），否则可能出现兼容性问题。
- 边缘端口仅用于连接终端设备，不应连接交换机。
- BPDU 保护触发后端口会被 shutdown，需手动 `undo shutdown` 恢复。
- MSTP 的域名和修订号须全网一致才能正确划分域。
- 生产环境建议手动指定根桥，避免默认选举导致次优拓扑。
