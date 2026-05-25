# H3C Comware V7 — 设备管理配置指南（NTP/SNMP/SSH/日志）

## SSH 服务配置
启用 SSH 供远程安全管理。

### 创建本地用户并启用 SSH
```
system-view
local-user admin class manage
 password simple Admin@123
 service-type ssh terminal
 authorization-attribute user-role network-admin
quit
ssh server enable
line vty 0 4
 authentication-mode scheme
 user-role network-admin
quit
```

### 生成 RSA 密钥对
首次启用 SSH 前需生成密钥：
```
system-view
public-key local create rsa
quit
```

### 配置 SSH 用户认证方式
```
system-view
ssh user admin service-type all authentication-type password
quit
```

## Telnet 配置（备用）
```
system-view
telnet server enable
line vty 0 4
 authentication-mode scheme
 user-role network-admin
quit
```

## NTP 时间同步
网络设备时间不准会导致日志、证书、审计等功能异常。
```
system-view
ntp-service unicast-server ntp.aliyun.com
ntp-service unicast-server cn.pool.ntp.org
quit
```
手动设置时区：
```
system-view
clock timezone Beijing add 08:00:00
quit
```

查看 NTP 状态：
```
display ntp-service status
display ntp-service sessions
display clock
```

## SNMP 配置
SNMP 用于网管平台监控设备状态。

### SNMPv2c 配置
```
system-view
snmp-agent
snmp-agent community read public
snmp-agent community write private
snmp-agent sys-info version v2c
quit
```

### SNMPv3 配置（更安全）
```
system-view
snmp-agent
snmp-agent group v3 monitorgroup authentication
snmp-agent usm-user v3 monitoruser monitorgroup authentication-mode md5 Auth@123
snmp-agent sys-info version v3
quit
```

查看 SNMP：
```
display snmp-agent community
display snmp-agent sys-info
display snmp-agent statistics
```

## 日志（Information Center）配置
```
system-view
info-center enable
info-center loghost 10.0.0.200
info-center source default loghost level informational
quit
```
查看本地日志缓冲区：
```
display logbuffer
display logbuffer summary
display trapbuffer
```

## 系统名称与 Banner
```
system-view
sysname Campus-Core-SW01
header login %
WARNING: Authorized access only!
%
quit
```

## 配置保存与恢复
保存当前运行配置到启动配置：
```
save
```
查看配置差异：
```
display current-configuration
display saved-configuration
display current-configuration diff
```
恢复出厂设置（高危操作）：
```
reset saved-configuration
reboot
```

## 设备重启
```
reboot
```

## 查看设备信息
```
display version
display device
display cpu-usage
display memory
display environment
display power
display fan
```

## 注意事项
- SSH 服务启用前须先生成 RSA 密钥对。
- SNMP community 字符串相当于密码，生产环境务必修改默认值。
- NTP 同步成功后 `display clock` 应显示正确时间。
- `reset saved-configuration` 和 `reboot` 为高危操作，本系统已硬阻断自动下发。
- 日志远程发送建议使用 syslog（UDP 514），便于集中审计。
