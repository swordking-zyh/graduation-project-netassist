# H3C Comware V7 — QoS 配置完整指南

## QoS 概述
Comware V7 QoS 基于 MF-QoS（Multi-Field QoS）框架，核心三要素：
- **Traffic Classifier（流分类器）**：匹配流量特征（IP、端口、DSCP、VLAN 等）
- **Traffic Behavior（流行为）**：定义动作（限速、标记、重定向、丢弃等）
- **QoS Policy（QoS 策略）**：将分类器与行为绑定，应用到接口或全局

---

## 基础 QoS 策略配置流程

### 第一步：定义流分类器
```
system-view
traffic classifier voice_cls operator and
 if-match dscp ef
quit
```
常用匹配条件：
- `if-match dscp <值>`：匹配 DSCP 值（ef=46，af11=10，cs0=0 等）
- `if-match ip-precedence <值>`：匹配 IP 优先级（0-7）
- `if-match acl <编号>`：匹配 ACL
- `if-match vlan-id <vlan-id>`：匹配 VLAN
- `if-match source-ip <地址> <掩码>`：匹配源 IP
- `if-match destination-port <端口>`：匹配目的 UDP/TCP 端口

### 第二步：定义流行为
```
system-view
traffic behavior voice_bhv
 remark dscp ef
 queue af bandwidth pct 30
quit
```
常用行为动作：
- `remark dscp <值>`：重标记 DSCP
- `remark ip-precedence <值>`：重标记 IP 优先级
- `car cir <bps> pir <bps> cbs <bytes> pbs <bytes>`：令牌桶限速
- `queue <af|ef|cs7|be> bandwidth pct <百分比>`：保证队列带宽
- `discard`：丢弃匹配流量

### 第三步：创建 QoS 策略并绑定
```
system-view
qos policy voice_policy
 classifier voice_cls behavior voice_bhv
quit
```

### 第四步：接口应用 QoS 策略
```
system-view
interface GigabitEthernet 1/0/1
 qos apply policy voice_policy inbound
quit
```
方向：`inbound`（入方向）或 `outbound`（出方向）

---

## 限速（CAR — Committed Access Rate）

### 接口入方向限速 10 Mbps
```
system-view
traffic classifier http_cls operator and
 if-match acl 3001
quit
traffic behavior http_limit
 car cir 10000 pir 20000 cbs 200000 pbs 400000 green pass red discard
quit
qos policy http_policy
 classifier http_cls behavior http_limit
quit
interface GigabitEthernet 1/0/2
 qos apply policy http_policy inbound
quit
```

---

## DSCP 重标记

### 将入口流量 IP Precedence 5 重标记为 DSCP EF
```
system-view
traffic classifier prec5_cls operator and
 if-match ip-precedence 5
quit
traffic behavior remark_ef
 remark dscp ef
quit
qos policy remark_policy
 classifier prec5_cls behavior remark_ef
quit
interface GigabitEthernet 1/0/3
 qos apply policy remark_policy inbound
quit
```

---

## 队列调度配置

### 配置 SP+WFQ 混合调度
```
system-view
interface GigabitEthernet 1/0/1
 qos scheduler-policy sp-wfq
quit
```

### 查看队列调度配置
```
display qos scheduler-policy interface GigabitEthernet 1/0/1
```

---

## 全局流量整形（GTS）

### 接口出方向整形为 100 Mbps
```
system-view
interface GigabitEthernet 1/0/1
 qos gts cir 100000 cbs 2000000
quit
```

---

## 验证命令
```
display qos policy global
display qos policy interface GigabitEthernet 1/0/1
display qos policy interface GigabitEthernet 1/0/1 inbound
display traffic classifier voice_cls
display traffic behavior voice_bhv
display qos car all
display qos queue statistics interface GigabitEthernet 1/0/1
```

---

## 删除 QoS 配置
```
system-view
interface GigabitEthernet 1/0/1
 undo qos apply policy voice_policy inbound
quit
undo qos policy voice_policy
undo traffic behavior voice_bhv
undo traffic classifier voice_cls
quit
```

---

## 常用槽位参数说明
| 槽位 | 说明 | 示例值 |
|------|------|--------|
| classifier_name | 流分类器名称 | voice_cls |
| behavior_name | 流行为名称 | voice_bhv |
| policy_name | QoS 策略名称 | voice_policy |
| interface | 接口名称 | GigabitEthernet 1/0/1 |
| direction | 应用方向 | inbound / outbound |
| dscp_value | DSCP 值 | ef / af11 / cs0 |
| cir | 承诺信息速率（kbps） | 10000 |
| bandwidth_pct | 队列保证带宽百分比 | 30 |
