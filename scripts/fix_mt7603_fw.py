#!/usr/bin/env python3
"""dsa-ppe(6.18)：让 kmod-mt7603 也装 mt7628_e1/e2 固件（MT7620 内建 2.4G wmac 需要）。

背景（#103 固件检查）：
    MT7620A 的 2.4G 是 SoC 内建 wmac（兼容 mediatek,mt7628-wmac）。mt7603e.ko 的
    soc 部分会 request_firmware("mt7628_e1.bin") / ("mt7628_e2.bin")。
    但 OpenWrt package/kernel/mt76/Makefile 里 KernelPackage/mt7603/install
    只在 CONFIG_TARGET_ramips_mt76x8 时装 mt7628_e1/e2，其它目标（含 mt7620）
    只装 mt7603_e1/e2（外挂 MT7603E 的固件）。于是 K2 固件 rootfs 的
    /lib/firmware 里缺 mt7628_e1.bin / mt7628_e2.bin，2.4G wmac probe 会失败。

    之前 #103 的 workflow 想从 build_dir 的 mt76 源码里把这两个文件拷到
    files/lib/firmware/ 兜底，但 a) find 的 -path 用了单引号，$f 不展开，永远
    找不到；b) files/ 覆盖层本身也没进 rootfs（见 #103 检查）。所以一直没生效。

    这里直接改 mt76 的 Makefile：在 mt7603 install 里无条件再拷
    mt7628_e1/e2 两份（幂等）。mt76 源里这两个文件总是存在（firmware/ 目录）。

用法（在 OpenWrt 源码根目录）：
    python3 ../scripts/fix_mt7603_fw.py
"""
import sys

MK = 'package/kernel/mt76/Makefile'
MARK = 'define KernelPackage/mt7603/install'
ADD = '\tcp $(PKG_BUILD_DIR)/firmware/mt7628_e1.bin $(PKG_BUILD_DIR)/firmware/mt7628_e2.bin $(1)/lib/firmware\n'


def main() -> int:
    with open(MK, encoding='utf-8') as fh:
        s = fh.read()
    if 'KernelPackage/mt7603/install' not in s:
        print('  mt76/Makefile: 找不到 KernelPackage/mt7603/install', file=sys.stderr)
        return 1
    i = s.index(MARK)
    j = s.index('endef', i)
    block = s[i:j]
    if 'mt7628_e1.bin $(PKG_BUILD_DIR)/firmware/mt7628_e2.bin' in block:
        print('  mt76/Makefile: already patched')
        return 0
    s = s[:j] + ADD + s[j:]
    with open(MK, 'w', encoding='utf-8') as fh:
        fh.write(s)
    print('  mt76/Makefile: mt7603/install 追加 mt7628_e1/e2')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
