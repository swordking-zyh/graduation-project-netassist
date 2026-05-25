# H3C Comware V7 — IRF（智能弹性架构）配置完整指南

## IRF 概述
IRF（Intelligent Resilient Framework）将多台物理设备虚拟化为一台逻辑设备，实现：
- 统一管理（一个 IP 管理整个 IRF）
- 跨设备链路聚合（提高上行带宽利用率）
- 1:N 冗余（Master 故障时 Slave 接管）

**IRF 核心概念：**
- **IRF Domain**：IRF 域编号，同域设备才能组 IRF（1-4294967295）
- **IRF Member ID**：成员编号，同域内唯一（1-9）
- **IRF-Port**：IRF 专用逻辑端口，绑定物理端口
- **Master/Slave**：通过选举产生主设备

---

## IRF 配置流程（以两台设备为例）

> **注意：IRF 配置需在各设备上分别操作，配置完成后重启生效。**

### 设备 1（将成为 Master，Member ID = 1）

#### 第一步：设置 Member ID
```
system-view
irf member 1 renumber 1
quit
```
若当前设备 ID 已为 1，此步可跳过。

#### 第二步：配置 IRF Domain
```
system-view
irf domain 10
quit
```

#### 第三步：配置 IRF 优先级（数值越大越优先成为 Master）
```
system-view
irf member 1 priority 32
quit
```

#### 第四步：配置 IRF-Port 并绑定物理接口
```
system-view
interface Ten-GigabitEthernet 1/0/49
 shutdown
quit
irf-port 1/1
 port group interface Ten-GigabitEthernet 1/0/49
quit
interface Ten-GigabitEthernet 1/0/49
 undo shutdown
quit
```
端口类型根据实际型号选择（GigabitEthernet、Ten-GigabitEthernet、FortyGigE）。

#### 第五步：保存配置并激活 IRF
```
save force
irf-port-configuration active
```

---

### 设备 2（将成为 Slave，Member ID = 2）

#### 第一步：修改 Member ID 为 2
```
system-view
irf member 1 renumber 2
quit
save force
reboot
```
> 重启后 Member ID 变为 2，重新登录继续操作。

#### 第二步：配置 IRF Domain（与 Master 相同）
```
system-view
irf domain 10
quit
```

#### 第三步：设置较低优先级
```
system-view
irf member 2 priority 1
quit
```

#### 第四步：配置 IRF-Port（对应连接 Master 的物理口）
```
system-view
interface Ten-GigabitEthernet 2/0/49
 shutdown
quit
irf-port 2/2
 port group interface Ten-GigabitEthernet 2/0/49
quit
interface Ten-GigabitEthernet 2/0/49
 undo shutdown
quit
```

#### 第五步：激活 IRF
```
save force
irf-port-configuration active
```

---

## MAD（多主检测）配置

MAD 防止 IRF 分裂（Split Brain）时多台设备同时作为 Master 运行。

### LACP MAD（推荐，需中间交换机支持）
```
system-view
interface Bridge-Aggregation 1
 mad enable
 mad exclude interface GigabitEthernet 1/0/1
quit
```

### BFD MAD
```
system-view
interface Vlan-interface 100
 mad bfd enable
 mad ip address 192.168.100.1 255.255.255.0 member 1
 mad ip address 192.168.100.2 255.255.255.0 member 2
quit
```

---

## 验证与管理

### 查看 IRF 状态
```
display irf
display irf topology
display irf configuration
display irf member
display irf link
```

### 查看 Master/Slave 选举结果
```
display irf member verbose
```

### 升级/修改成员优先级
```
system-view
irf member 2 priority 10
quit
```

### IRF 分裂恢复（Recovery）
```
irf mad recovery
```

---

## 删除/解散 IRF

### 将 Slave 从 IRF 中移除
```
system-view
undo irf-port 2/1
undo irf-port 2/2
quit
```

---

## 常用槽位参数说明
| 槽位 | 说明 | 示例值 |
|------|------|--------|
| irf_domain | IRF 域编号 | 10 |
| member_id | IRF 成员编号 | 1 / 2 |
| new_member_id | 重编号后的成员 ID | 2 |
| priority | IRF 优先级（1-32） | 32 |
| irf_port | IRF 逻辑端口 | 1/1 / 2/2 |
| interface | 绑定到 IRF-Port 的物理接口 | Ten-GigabitEthernet 1/0/49 |
| mad_ip | MAD 检测 IP 地址 | 192.168.100.1 |
