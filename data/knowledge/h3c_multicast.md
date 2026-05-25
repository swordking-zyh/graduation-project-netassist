# H3C Comware V7 — 组播配置完整指南

## 组播概述
Comware V7 组播核心协议栈：
- **IGMP（Internet Group Management Protocol）**：主机与三层设备之间的组成员管理
- **IGMP Snooping**：二层交换机监听 IGMP 报文，实现组播流量按需转发
- **PIM（Protocol Independent Multicast）**：路由器间组播路由协议（SM/DM/SSM）
- **MLD**：IPv6 组播的成员管理协议（对应 IGMP）

---

## IGMP Snooping（二层组播，常用于接入交换机）

### 全局及 VLAN 使能 IGMP Snooping
```
system-view
igmp-snooping enable
quit
system-view
vlan 10
 igmp-snooping enable
quit
```

### 配置 IGMP Snooping 查询器
```
system-view
vlan 10
 igmp-snooping querier enable
 igmp-snooping querier source-address 192.168.10.1
quit
```

### 配置静态组播成员端口
```
system-view
vlan 10
 igmp-snooping static-group 239.1.1.1 interface GigabitEthernet 1/0/2
quit
```

### 查看 IGMP Snooping 状态
```
display igmp-snooping
display igmp-snooping group vlan 10
display igmp-snooping statistics
```

---

## IGMP（三层组播，在三层交换机/路由器上运行）

### 接口使能 IGMP
```
system-view
multicast routing-enable
interface Vlan-interface 10
 igmp enable
 igmp version 3
quit
```
IGMP 版本：
- `version 1`：基础版，不支持指定信源
- `version 2`：支持 Leave，Comware 默认版本
- `version 3`：支持 SSM（特定信源组播）

### 配置 IGMP 查询间隔
```
system-view
interface Vlan-interface 10
 igmp timer query 60
 igmp timer other-querier-present 120
quit
```

### 查看 IGMP 信息
```
display igmp group
display igmp interface Vlan-interface 10
display igmp routing-table
```

---

## PIM-SM（Protocol Independent Multicast — Sparse Mode）

### 启用组播路由并配置 PIM-SM
```
system-view
multicast routing-enable
interface GigabitEthernet 1/0/1
 pim sm
 igmp enable
quit
interface GigabitEthernet 1/0/2
 pim sm
quit
```

### 配置 RP（汇聚点）— 静态 RP
```
system-view
pim
 static-rp 10.0.0.1
quit
```

### 配置 RP — 动态 BSR/C-RP
```
system-view
pim
 c-bsr GigabitEthernet 1/0/1
 c-rp GigabitEthernet 1/0/1 group-policy 2000
quit
acl number 2000
 rule permit source 239.0.0.0 0.255.255.255
quit
```

### 查看 PIM 状态
```
display pim neighbor
display pim rp-info
display pim routing-table
display multicast routing-table
display multicast forwarding-table
```

---

## PIM-SSM（特定信源组播，需要 IGMP v3）

### 配置 SSM 地址范围
```
system-view
pim
 ssm-policy 2001
quit
acl number 2001
 rule permit source 232.0.0.0 0.255.255.255
quit
```

---

## 组播 VLAN（Multicast VLAN，用于优化组播复制）

### 配置组播 VLAN
```
system-view
vlan 100
 multicast-vlan enable
 port GigabitEthernet 1/0/1 to GigabitEthernet 1/0/8
quit
```

---

## 删除组播配置
```
system-view
interface GigabitEthernet 1/0/1
 undo pim sm
 undo igmp enable
quit
undo multicast routing-enable
quit
```

```
system-view
vlan 10
 undo igmp-snooping enable
quit
undo igmp-snooping enable
quit
```

---

## 常用槽位参数说明
| 槽位 | 说明 | 示例值 |
|------|------|--------|
| interface | 接口名称 | GigabitEthernet 1/0/1 / Vlan-interface 10 |
| vlan_id | VLAN 编号 | 10 |
| group_address | 组播组地址（D 类） | 239.1.1.1 |
| source_address | 组播信源地址 | 192.168.1.100 |
| rp_address | RP 地址 | 10.0.0.1 |
| igmp_version | IGMP 版本 | 2 / 3 |
| pim_mode | PIM 模式 | sm / dm / ssm |
