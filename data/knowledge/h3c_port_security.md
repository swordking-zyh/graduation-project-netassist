# H3C Comware V7 — 端口安全与 AAA 认证配置指南

## 端口安全（Port Security）概述
端口安全通过限制端口学习到的 MAC 地址数量和来源来阻止非法接入，常用于接入层交换机。

## 启用端口安全并限制 MAC 数量
```
system-view
interface GigabitEthernet1/0/1
 port-security enable
 port-security max-mac-count 3
quit
```
该端口最多学习 3 个 MAC 地址，超出后根据 intrusion-mode 策略处理。

## 配置违规处理策略
```
system-view
interface GigabitEthernet1/0/1
 port-security port-mode autolearn
 port-security intrusion-mode blockmac
quit
```
intrusion-mode 可选值：
- `blockmac`：丢弃违规 MAC 的帧（默认）
- `disableport`：关闭端口
- `disableport-temporarily`：临时关闭端口一段时间后自动恢复

## 配置静态安全 MAC
手动绑定允许通过的 MAC 地址：
```
system-view
interface GigabitEthernet1/0/1
 port-security enable
 port-security mac-address security 0000-5e00-0001 vlan 10
quit
```

## 配置 Sticky MAC
端口学习到的 MAC 自动转换为静态安全 MAC，重启不丢失：
```
system-view
interface GigabitEthernet1/0/1
 port-security port-mode secure
 port-security mac-address sticky
quit
```

## 查看端口安全状态
```
display port-security interface GigabitEthernet1/0/1
display port-security mac-address security
display mac-address
display mac-address interface GigabitEthernet1/0/1
```

---

# AAA 认证配置

## AAA 概述
AAA（Authentication, Authorization, Accounting）提供集中式身份认证与权限管理。

## 本地 AAA 认证
创建本地用户并配置 AAA 方案：
```
system-view
local-user operator class manage
 password simple Oper@123
 service-type ssh terminal
 authorization-attribute user-role network-operator
quit
local-user admin class manage
 password simple Admin@123
 service-type ssh terminal
 authorization-attribute user-role network-admin
quit
```

## RADIUS 远程认证
对接 RADIUS 服务器实现集中认证：
```
system-view
radius scheme rad1
 primary authentication 10.0.0.100 1812
 primary accounting 10.0.0.100 1813
 key authentication Radius@Key
 key accounting Radius@Key
 user-name-format without-domain
quit
domain default
 authentication login radius-scheme rad1 local
 authorization login radius-scheme rad1 local
 accounting login radius-scheme rad1 local
quit
```
`local` 作为兜底方式，当 RADIUS 不可达时回退到本地认证。

## 密码策略
```
system-view
password-control enable
password-control length 8
password-control complexity same-character check
password-control aging aging-time 90
password-control login-attempt 5 exceed lock-time 30
quit
```

## VTY 线路认证方式
```
system-view
line vty 0 4
 authentication-mode scheme
 user-role network-admin
quit
```
`scheme` 表示使用 AAA 方案认证。

## Console 口认证
```
system-view
line aux 0
 authentication-mode scheme
quit
```

## 用户角色
H3C 预定义角色：
- `network-admin`：最高权限，可执行所有命令
- `network-operator`：只读权限，只能查看不能修改
- `level-0` 到 `level-15`：分级权限

查看当前用户角色：
```
display users
display local-user
display line
```

## 查看 AAA 相关信息
```
display domain
display radius scheme
display local-user
display password-control
```

## 注意事项
- 端口安全会增加 CPU 开销，不建议在核心/汇聚层使用。
- `disableport` 模式下端口被关后须管理员手动恢复。
- RADIUS 密钥须与服务器端一致，否则认证失败。
- 密码策略启用后过于简单的密码会被拒绝。
- 建议为不同管理员分配不同用户角色，遵循最小权限原则。
- Console 口配置认证前确保有可用的本地用户，否则可能锁死设备。
