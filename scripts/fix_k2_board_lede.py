#!/usr/bin/env python3
"""给 lede（coolsnowwolf/lede）的 MT7620 02_network 补上 K2 32M/16M 板名分支。

背景（#107 固件检查）：
    我们的 DTS compatible 是 phicomm,k2-32m / phicomm,k2-16m，但 lede 的
    target/linux/ramips/mt7620/base-files/etc/board.d/02_network 的 case
    分支只有 phicomm,k2-v22.4 / k2-v22.5 / k2g / psg1218b。case 没有 default
    分支，板名不匹配就什么都不做 -> /etc/config/network 没有 switch 的
    lan/wan 划分、也没有 MAC 地址设置。

    这里把 phicomm,k2-32m / phicomm,k2-16m 插入到两处 phicomm,k2-v22.4
    所在的组里（ramips_setup_interfaces 的 switch 端口映射 + ramips_setup_macs
    的 WAN MAC 来源），跟 k2-v22.4 同配置（0:lan:4 1:lan:3 2:lan:2 3:lan:1
    4:wan 6@eth0；wan_mac 取自 factory 0x2e）。

幂等：已经插入过就跳过。
用法（在 OpenWrt 源码根目录）：
    python3 ../scripts/fix_k2_board_lede.py
"""
import sys

F = 'target/linux/ramips/mt7620/base-files/etc/board.d/02_network'
ANCHOR = '\tphicomm,k2-v22.4|\\\n'
INSERT = '\tphicomm,k2-32m|\\\n\tphicomm,k2-16m|\\\n'


def main() -> int:
    with open(F, encoding='utf-8') as fh:
        s = fh.read()
    if 'phicomm,k2-32m|' in s:
        print('  02_network: already patched')
        return 0
    n = s.count(ANCHOR)
    if n == 0:
        print('  02_network: 找不到 phicomm,k2-v22.4 锚点，跳过', file=sys.stderr)
        return 1
    s = s.replace(ANCHOR, INSERT + ANCHOR)
    with open(F, 'w', encoding='utf-8') as fh:
        fh.write(s)
    print(f'  02_network: inserted k2-32m/k2-16m at {n} anchor(s)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
