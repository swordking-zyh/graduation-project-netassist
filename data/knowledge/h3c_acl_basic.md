# H3C Comware V7 — 基本 ACL 片段（IPv4）

## 高级 ACL 编号范围说明（常见约定）
具体以设备版本文档为准；以下为课堂/实验常用说明性描述：高级 ACL 可使用 3000～3999 段规则定义更精细的匹配。

## 示例：基本访问控制思路
定义规则允许源网段访问某目的，再应用到接口入方向（示例命令为教学向简化，生产需按策略细化）。

```
system-view
acl advanced 3000
 rule 0 permit ip source 192.168.10.0 0.0.0.255 destination 192.168.20.0 0.0.0.255
quit
interface GigabitEthernet1/0/1
 packet-filter 3000 inbound
quit
```

## 查看 ACL
```
display acl all
```

## 注意
`packet-filter` 与 `qos policy` 等应用方式因版本与特性差异较大；错误应用可能导致业务中断，应在变更窗口操作并做好回滚。
