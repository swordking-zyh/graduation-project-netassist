# H3C Comware V7 — VLAN 与二层端口（摘录式知识点）

## 创建 VLAN 并命名
进入系统视图后创建 VLAN，可指定名称便于运维识别。

```
system-view
vlan 10
 name office-vlan10
quit
```

## 将 Access 端口加入 VLAN
假设端口为 GigabitEthernet1/0/1，作为 Access 加入 VLAN 10。

```
system-view
interface GigabitEthernet1/0/1
 port link-type access
 port access vlan 10
quit
```

## Trunk 允许 VLAN 通过
将端口配置为 Trunk，并允许指定 VLAN 通过（示例允许 10 与 20）。

```
system-view
interface GigabitEthernet1/0/48
 port link-type trunk
 port trunk permit vlan 10 20
quit
```

## 查看 VLAN 与端口
```
display vlan
display interface GigabitEthernet1/0/1
```

## 注意
不同机型接口命名可能为 Ten-GigabitEthernet；批量端口可使用 `interface range` 语法（视版本与机型而定），生产环境请以对应版本《命令参考》为准。
