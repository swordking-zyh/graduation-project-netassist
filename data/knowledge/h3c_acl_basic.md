# H3C Comware V7 — ACL 访问控制列表完整指南

## ACL 编号范围
- 基本 ACL：2000–2999（仅匹配源 IP）
- 高级 ACL：3000–3999（匹配源/目的 IP、协议、端口）
- 二层 ACL：4000–4999（匹配 MAC 地址）

## 基本 ACL 示例
仅基于源 IP 过滤。允许 192.168.10.0/24 网段访问：
```
system-view
acl basic 2000
 rule 0 permit source 192.168.10.0 0.0.0.255
 rule 5 deny source any
quit
```

## 高级 ACL 示例 — 允许特定流量
允许源网段访问目的网段，阻止其余流量：
```
system-view
acl advanced 3000
 rule 0 permit ip source 192.168.10.0 0.0.0.255 destination 192.168.20.0 0.0.0.255
 rule 5 deny ip source any destination any
quit
```

## 高级 ACL — 按协议和端口过滤
允许 HTTP 和 HTTPS 流量：
```
system-view
acl advanced 3001
 rule 0 permit tcp source any destination any destination-port eq 80
 rule 5 permit tcp source any destination any destination-port eq 443
 rule 10 deny tcp source any destination any
quit
```

## 高级 ACL — 允许 ICMP（ping）
```
system-view
acl advanced 3002
 rule 0 permit icmp source any destination any
quit
```

## 高级 ACL — 禁止某个主机
```
system-view
acl advanced 3003
 rule 0 deny ip source 192.168.10.100 0 destination any
 rule 100 permit ip source any destination any
quit
```

## 将 ACL 应用到接口（packet-filter）
在接口入方向或出方向应用 ACL：
```
system-view
interface GigabitEthernet1/0/1
 packet-filter 3000 inbound
quit
```
出方向应用：
```
system-view
interface GigabitEthernet1/0/2
 packet-filter 3001 outbound
quit
```

## 将 ACL 应用到 VTY 线路（限制远程登录源）
```
system-view
acl basic 2010
 rule 0 permit source 10.0.0.0 0.0.0.255
 rule 5 deny source any
quit
line vty 0 4
 acl 2010 inbound
quit
```

## 删除 ACL 规则
删除单条规则：
```
system-view
acl advanced 3000
 undo rule 5
quit
```
删除整个 ACL：
```
system-view
undo acl 3000
quit
```

## 取消接口上的 ACL 应用
```
system-view
interface GigabitEthernet1/0/1
 undo packet-filter 3000 inbound
quit
```

## 查看 ACL
```
display acl all
display acl 3000
display packet-filter interface GigabitEthernet1/0/1
```
- `display acl all` 列出所有 ACL 及其规则
- `display acl 3000` 查看指定编号 ACL 的规则详情与匹配计数
- `display packet-filter` 查看接口上已应用的 ACL

## ACL 规则匹配原则
- 规则按编号从小到大顺序匹配，命中即停止。
- 隐含末尾 deny all（如果所有显式规则都未命中则丢弃）。
- 通配掩码 0.0.0.255 表示匹配前 24 位；0 表示精确匹配该主机。
- `source any` 匹配所有源地址，`destination any` 匹配所有目的地址。

## 注意事项
- 错误应用 ACL 可能导致业务中断，应在变更窗口操作并做好回滚准备。
- 删除 ACL 前需先从接口取消应用（`undo packet-filter`）。
- 基本 ACL 与高级 ACL 编号不可重叠使用。
- `packet-filter` 与 `traffic-filter` 是不同命令，具体取决于设备版本。
