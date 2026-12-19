#!/usr/bin/env python3
"""给 lede（coolsnowwolf/lede）的 ar8216 驱动打 6.18 fortify-string 兼容补丁。

背景（#104）：
    drivers/net/phy/ar8216.c:1430 的
        memset(&priv->vlan, 0, sizeof(struct ar8xxx_priv) - offsetof(..., vlan));
    在 6.18 的 fortify-string.h 下触发
        -Werror=attribute-warning: call to '__write_overflow_field'
    内核编译直接失败。

背景（#105）：
    drivers/net/phy/ar8327.c:187 的 `/* fallthrough */` 注释（在 case 2 末尾）
    在 6.18 gcc 下不被识别，触发 -Werror=implicit-fallthrough=。
    官方 openwrt master 已把它改成 `fallthrough;` 语句。本脚本同样改掉。

上游 openwrt main 已修：把 struct ar8xxx_priv 里 “reset 时清零”的那批字段用
struct_group(ar8xxx_priv_volatile, ...) 包起来，然后把 memset 改成对
priv->ar8xxx_priv_volatile 做。本脚本把这两处改法搬过来（幂等）。

用法（在 OpenWrt 源码根目录）：
    python3 ../scripts/fix_ar8216_lede.py
"""
import sys

H = 'target/linux/generic/files/drivers/net/phy/ar8216.h'
C = 'target/linux/generic/files/drivers/net/phy/ar8216.c'

OLD_H = """\t/* all fields below are cleared on reset */
\tbool vlan;

\tu16 vlan_id[AR8XXX_MAX_VLANS];
\tu8 vlan_table[AR8XXX_MAX_VLANS];
\tu8 vlan_tagged;
\tu16 pvid[AR8X16_MAX_PORTS];
\tint arl_age_time;

\t/* mirroring */
\tbool mirror_rx;
\tbool mirror_tx;
\tint source_port;
\tint monitor_port;
\tu8 port_vlan_prio[AR8X16_MAX_PORTS];
};
"""

NEW_H = """\t/* all fields below are cleared on reset */
\tstruct_group(ar8xxx_priv_volatile,
\t\tbool vlan;

\t\tu16 vlan_id[AR8XXX_MAX_VLANS];
\t\tu8 vlan_table[AR8XXX_MAX_VLANS];
\t\tu8 vlan_tagged;
\t\tu16 pvid[AR8X16_MAX_PORTS];
\t\tint arl_age_time;

\t\t/* mirroring */
\t\tbool mirror_rx;
\t\tbool mirror_tx;
\t\tint source_port;
\t\tint monitor_port;
\t\tu8 port_vlan_prio[AR8X16_MAX_PORTS];
\t);
};
"""

OLD_C = ("\tmemset(&priv->vlan, 0, sizeof(struct ar8xxx_priv) -\n"
         "\t\toffsetof(struct ar8xxx_priv, vlan));\n")
NEW_C = "\tmemset(&priv->ar8xxx_priv_volatile, 0, sizeof(priv->ar8xxx_priv_volatile));\n"

A = 'target/linux/generic/files/drivers/net/phy/ar8327.c'
OLD_A = '\t\t/* fallthrough */\n'
NEW_A = '\t\tfallthrough;\n'


def main() -> int:
    ok = True
    with open(H, encoding='utf-8') as fh:
        h = fh.read()
    if 'struct_group(ar8xxx_priv_volatile' in h:
        print('  ar8216.h: already patched')
    elif OLD_H in h:
        with open(H, 'w', encoding='utf-8') as fh:
            fh.write(h.replace(OLD_H, NEW_H, 1))
        print('  ar8216.h: wrapped fields in struct_group(ar8xxx_priv_volatile)')
    else:
        print('  ar8216.h: 找不到锚点（lede 版本变了？），跳过', file=sys.stderr)
        ok = False

    with open(C, encoding='utf-8') as fh:
        c = fh.read()
    if NEW_C.strip() in c:
        print('  ar8216.c: already patched')
    elif OLD_C in c:
        with open(C, 'w', encoding='utf-8') as fh:
            fh.write(c.replace(OLD_C, NEW_C, 1))
        print('  ar8216.c: memset -> ar8xxx_priv_volatile')
    else:
        print('  ar8216.c: 找不到锚点（lede 版本变了？），跳过', file=sys.stderr)
        ok = False

    with open(A, encoding='utf-8') as fh:
        a = fh.read()
    if '\t\tfallthrough;\n' in a:
        print('  ar8327.c: already patched')
    elif OLD_A in a:
        with open(A, 'w', encoding='utf-8') as fh:
            fh.write(a.replace(OLD_A, NEW_A, 1))
        print('  ar8327.c: /* fallthrough */ -> fallthrough;')
    else:
        print('  ar8327.c: 找不到锚点（lede 版本变了？），跳过', file=sys.stderr)
        ok = False

    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
