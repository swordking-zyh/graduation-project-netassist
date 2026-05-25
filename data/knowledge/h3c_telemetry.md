# H3C Comware V7 — Telemetry（网络遥测）配置完整指南

## Telemetry 概述
H3C Comware V7 Telemetry 提供基于订阅的实时数据推送机制，取代传统 SNMP 轮询：
- **gRPC Dial-out**：设备主动向采集器推送数据（常用）
- **gRPC Dial-in**：采集器主动连接设备订阅数据
- **数据编码**：Protobuf（高效压缩）或 JSON

**核心概念：**
- **Sensor Path**：数据采集路径，指定采集哪类数据（接口统计、CPU、BGP 等）
- **Subscription**：订阅实例，绑定 Sensor Path 与目标采集器
- **Collector**：数据采集器（如 Telegraf + InfluxDB + Grafana 栈）

---

## 基础 gRPC Telemetry 配置（Dial-out 模式）

### 第一步：使能 gRPC 服务
```
system-view
grpc
 enable
quit
```

### 第二步：配置 gRPC 服务参数
```
system-view
grpc
 server enable
 port 50051
 tls disable
quit
```
> 生产环境建议使能 TLS，测试环境可禁用。

### 第三步：配置 Telemetry 订阅（Dial-out）
```
system-view
telemetry
 subscription sub_interface
  local-source-address 10.0.0.1
  receiver ip 10.0.0.100 port 57000 protocol grpc
  sensor-group sg_interface
  sample-interval 10
quit
quit
```

### 第四步：配置 Sensor Group（采集路径）
```
system-view
telemetry
 sensor-group sg_interface
  sensor-path Interfaces/Interface/State/Counters
  sensor-path Interfaces/Interface/State/OperStatus
quit
quit
```

---

## 常用 Sensor Path（数据采集路径）

| 类别 | Sensor Path |
|------|-------------|
| 接口统计（收发包、带宽） | `Interfaces/Interface/State/Counters` |
| 接口状态（Up/Down） | `Interfaces/Interface/State/OperStatus` |
| CPU 使用率 | `Components/Component/Cpu/State/UsageInstant` |
| 内存使用率 | `Components/Component/Memory/State/Used` |
| BGP 邻居状态 | `NetworkInstances/NetworkInstance/Protocols/Protocol/Bgp/Neighbors/Neighbor/State` |
| OSPF 邻居 | `NetworkInstances/NetworkInstance/Protocols/Protocol/Ospf/Areas/Area/Interfaces` |
| ARP 表 | `Arps/Arp` |
| 路由表 | `NetworkInstances/NetworkInstance/Afts/Ipv4Unicast/Entry` |

---

## 采样间隔与事件触发

### 定时采样（每 30 秒）
```
system-view
telemetry
 subscription sub_cpu
  sensor-group sg_cpu
  sample-interval 30
quit
quit
```

### 事件触发（On-Change，状态变化时立即推送）
```
system-view
telemetry
 subscription sub_link
  sensor-group sg_interface
  suppress-redundant
  heartbeat-interval 600
quit
quit
```

---

## gRPC Dial-in 模式（采集器主动连接）

Dial-in 模式由采集器（如 gNMIc）发起连接，设备侧仅需使能 gRPC：
```
system-view
grpc
 enable
 server enable
 port 50051
quit
```
采集器端通过 gNMI `Subscribe` RPC 发起订阅，设备按订阅配置推送数据。

---

## NETCONF（基于 XML 的配置管理协议）

NETCONF 也是 Telemetry 生态的一部分，用于配置下发和状态查询：

### 使能 NETCONF over SSH
```
system-view
netconf ssh server enable
quit
```

### 查看 NETCONF 会话
```
display netconf session all
```

---

## sFlow（流量采样，适合高带宽链路分析）

### 配置 sFlow 采样
```
system-view
sflow agent ip 10.0.0.1
sflow collector 1 ip 10.0.0.200 port 6343
interface GigabitEthernet 1/0/1
 sflow sampling-rate 1000
 sflow flow collector 1
 sflow counter collector 1
 sflow counter interval 60
quit
```

---

## 验证命令
```
display grpc
display telemetry subscription all
display telemetry subscription sub_interface verbose
display telemetry sensor-group all
display netconf session all
display sflow
display sflow collector
```

---

## 删除 Telemetry 配置
```
system-view
telemetry
 undo subscription sub_interface
 undo sensor-group sg_interface
quit
undo telemetry
quit
system-view
grpc
 undo enable
quit
```

---

## 常用槽位参数说明
| 槽位 | 说明 | 示例值 |
|------|------|--------|
| subscription_name | 订阅名称 | sub_interface |
| sensor_group_name | Sensor Group 名称 | sg_interface |
| sensor_path | 数据采集路径 | Interfaces/Interface/State/Counters |
| collector_ip | 采集器 IP 地址 | 10.0.0.100 |
| collector_port | 采集器端口 | 57000 |
| sample_interval | 采样间隔（秒） | 10 / 30 |
| local_source_ip | 设备源地址 | 10.0.0.1 |
| grpc_port | gRPC 监听端口 | 50051 |
| sflow_rate | sFlow 采样率（N中取1） | 1000 |
