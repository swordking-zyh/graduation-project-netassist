# H3C Comware V7 — 路由配置完整指南（静态路由与策略路由）

## 添加静态路由
指定目的网络、掩码与下一跳，报文将沿该路径转发。需确保下一跳地址可达（属于本机直连网段或已有路由指向）。
```
system-view
ip route-static 10.2.0.0 255.255.0.0 192.168.1.1
quit
```

## 添加带优先级的静态路由
preference 值越小优先级越高（缺省为 60），可用于实现主备路径切换。
```
system-view
ip route-static 10.2.0.0 255.255.0.0 192.168.1.1 preference 50
quit
```

## 默认路由（缺省路由）
将未知目的地流量全部导向指定下一跳。生产环境慎用，需评估对全网流量走向的影响。
```
system-view
ip route-static 0.0.0.0 0.0.0.0 192.168.1.254
quit
```

## 浮动路由（备份路径）
通过设置较高 preference 值实现备份：主路径失效后自动切换至备路径。
```
system-view
ip route-static 10.2.0.0 255.255.0.0 192.168.1.1 preference 50
ip route-static 10.2.0.0 255.255.0.0 192.168.2.1 preference 100
quit
```

## 指定出接口的静态路由
在点对点链路上可指定出接口代替下一跳：
```
system-view
ip route-static 10.2.0.0 255.255.0.0 GigabitEthernet1/0/1
quit
```

## 黑洞路由（Null 路由）
将特定流量引入 NULL0 接口丢弃，常用于路由汇总时防止环路或主动阻断。
```
system-view
ip route-static 10.2.0.0 255.255.0.0 NULL0
quit
```

## 带描述的静态路由
```
system-view
ip route-static 10.2.0.0 255.255.0.0 192.168.1.1 description To-Branch-Office
quit
```

## 删除静态路由
删除时参数须与添加时完全一致。
```
system-view
undo ip route-static 10.2.0.0 255.255.0.0 192.168.1.1
quit
```

## 等价多路径（ECMP）
同目的网络配置多条相同 preference 路由即自动负载均衡：
```
system-view
ip route-static 10.2.0.0 255.255.0.0 192.168.1.1 preference 60
ip route-static 10.2.0.0 255.255.0.0 192.168.2.1 preference 60
quit
```
Comware V7 默认 ECMP 上限为 8 条。

## 策略路由（PBR）基础
按源地址或其他条件分流，优先于路由表。例：源 192.168.10.0/24 走 ISP-A，其他走 ISP-B。
```
system-view
acl advanced 3100
 rule 0 permit ip source 192.168.10.0 0.0.0.255
quit
traffic classifier tc-isp-a
 if-match acl 3100
quit
traffic behavior tb-isp-a
 redirect ip-nexthop 202.96.1.1
quit
qos policy qp-pbr
 classifier tc-isp-a behavior tb-isp-a
quit
interface Vlan-interface10
 qos apply policy qp-pbr inbound
quit
```

## 查看路由表
```
display ip routing-table
display ip routing-table protocol static
display ip routing-table verbose
display ip routing-table 10.2.0.0
display ip routing-table statistics
```
- 路由表展示「目的/掩码、协议、优先级、Metric、下一跳、出接口」。
- `protocol static` 仅过滤显示静态路由。
- `statistics` 展示各协议路由条数汇总。

## 注意事项
- 下一跳必须属于本机直连网段或存在递归路由，否则路由不会生效（状态为 Inactive）。
- 同一目的网络存在多条等 preference 路由时，按等价多路径（ECMP）负载分担。
- 删除路由需与添加时参数完全一致（目的、掩码、下一跳），否则不会匹配到已有条目。
- 黑洞路由常与路由汇总配合使用，避免汇总范围内不存在的网段产生路由环路。
- 策略路由优先级高于路由表，配置错误可能导致流量走向异常。
