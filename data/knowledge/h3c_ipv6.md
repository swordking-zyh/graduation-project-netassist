# H3C Comware V7 — IPv6 配置完整指南

## IPv6 地址类型
- **单播地址**：全球单播（2000::/3）、链路本地（FE80::/10）、唯一本地（FC00::/7）
- **多播地址**：FF00::/8
- **任播地址**：从单播地址空间分配，标注为 anycast

---

## 接口 IPv6 地址配置

### 配置全球单播 IPv6 地址
```
system-view
ipv6
interface GigabitEthernet 1/0/1
 ipv6 address 2001:db8:1::1/64
quit
```
注意：全局先执行 `ipv6` 命令使能 IPv6 转发。

### 配置链路本地地址（手动指定）
```
system-view
interface GigabitEthernet 1/0/1
 ipv6 address FE80::1 link-local
quit
```

### 自动生成链路本地地址（基于 EUI-64）
```
system-view
interface GigabitEthernet 1/0/1
 ipv6 address auto link-local
quit
```

### 配置 EUI-64 自动地址
```
system-view
interface GigabitEthernet 1/0/1
 ipv6 address 2001:db8:1:: 64 eui-64
quit
```

### Vlan-interface 配置 IPv6
```
system-view
ipv6
interface Vlan-interface 10
 ipv6 address 2001:db8:10::1/64
quit
```

### 删除 IPv6 地址
```
system-view
interface GigabitEthernet 1/0/1
 undo ipv6 address 2001:db8:1::1/64
quit
```

---

## IPv6 静态路由

### 添加 IPv6 静态路由
```
system-view
ipv6 route-static 2001:db8:2:: 64 2001:db8:1::2
quit
```

### 添加带接口的 IPv6 静态路由（链路本地下一跳）
```
system-view
ipv6 route-static 2001:db8:3:: 64 GigabitEthernet 1/0/1 FE80::2
quit
```

### 添加 IPv6 默认路由
```
system-view
ipv6 route-static :: 0 2001:db8:1::254
quit
```

### 删除 IPv6 静态路由
```
system-view
undo ipv6 route-static 2001:db8:2:: 64 2001:db8:1::2
quit
```

---

## NDP（邻居发现协议）

### 配置 RA（路由通告）使路由器发布前缀
```
system-view
interface GigabitEthernet 1/0/1
 undo ipv6 nd ra halt
 ipv6 nd ra interval 200
quit
```

### 配置 RA 前缀（SLAAC 前缀通告）
```
system-view
interface GigabitEthernet 1/0/1
 ipv6 nd ra prefix 2001:db8:1::/64
quit
```

### 查看邻居表
```
display ipv6 neighbors all
display ipv6 neighbors GigabitEthernet 1/0/1
```

---

## DHCPv6（有状态 IPv6 地址分配）

### 配置 DHCPv6 地址池
```
system-view
dhcpv6 pool pool1
 address prefix 2001:db8:1::/64
 dns-server 2001:4860:4860::8888
quit
```

### 接口使能 DHCPv6 服务器
```
system-view
interface GigabitEthernet 1/0/1
 dhcpv6 server pool1
quit
```

---

## IPv6 ACL

### 创建 IPv6 ACL（基本，编号 2000-2999）
```
system-view
acl ipv6 number 2000
 rule permit source 2001:db8::/32
quit
```

### 创建 IPv6 高级 ACL（编号 3000-3999）
```
system-view
acl ipv6 number 3000
 rule permit tcp source 2001:db8:1::/64 destination 2001:db8:2::1/128 destination-port eq 80
quit
```

### 应用 IPv6 ACL 到接口
```
system-view
interface GigabitEthernet 1/0/1
 packet-filter ipv6 3000 inbound
quit
```

---

## OSPFv3（IPv6 路由协议）

### 配置 OSPFv3
```
system-view
ospfv3 1
 router-id 1.1.1.1
quit
interface GigabitEthernet 1/0/1
 ospfv3 1 area 0
quit
```

---

## 验证命令
```
display ipv6 interface brief
display ipv6 interface GigabitEthernet 1/0/1
display ipv6 routing-table
display ipv6 routing-table verbose
display ipv6 neighbors all
display ipv6 statistics
display ipv6 nd ra GigabitEthernet 1/0/1
display dhcpv6 server pool
```

---

## 常用槽位参数说明
| 槽位 | 说明 | 示例值 |
|------|------|--------|
| interface | 接口名称 | GigabitEthernet 1/0/1 |
| ipv6_address | IPv6 地址（含前缀长度） | 2001:db8:1::1/64 |
| ipv6_prefix | IPv6 网络前缀 | 2001:db8:2::/64 |
| ipv6_next_hop | IPv6 下一跳地址 | 2001:db8:1::2 |
| prefix_len | 前缀长度 | 64 / 128 |
| vlan_id | VLAN 编号（用于 Vlan-interface） | 10 |
