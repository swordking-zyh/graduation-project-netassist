# H3C Comware V7 — 三层接口与 IP 地址（摘录）

## VLAN 接口（SVI）配置 IP
先确保 VLAN 存在，再配置 VLAN 接口地址（示例 VLAN 10，网关 192.168.10.1/24）。

```
system-view
interface Vlan-interface10
 ip address 192.168.10.1 255.255.255.0
quit
```

## 物理三层口配置 IP（若端口为三层路由口）
部分场景需将二层口切换为三层口后再配 IP，具体依赖机型与配置模式；通用示例：

```
system-view
interface GigabitEthernet1/0/1
 port link-mode route
 ip address 10.0.0.1 255.255.255.252
quit
```

## 查看 IP 与接口状态
```
display ip interface brief
display interface Vlan-interface10
```

## 注意
掩码需与规划一致；同一网段多地址时注意地址冲突与路由指向。
