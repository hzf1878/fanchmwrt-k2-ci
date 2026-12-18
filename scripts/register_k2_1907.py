#!/usr/bin/env python3
"""在 OpenWrt 19.07 的 ramips mt7620.mk 里注册 phicomm_k2-32m 设备。

19.07 只有 psg1218a/psg1218b/k2g，没有 k2-32m。19.07 的设备定义格式是老的
（DTS := 大写名，用 DEVICE_TITLE 而不是 DEVICE_MODEL），这里按老格式加。
"""
import sys

MK = 'target/linux/ramips/image/mt7620.mk'

BLOCK = """define Device/phicomm_k2-32m
  DTS := MT7620A_PHICOMM_K2-32M
  IMAGE_SIZE := 32448k
  DEVICE_TITLE := Phicomm K2 (32M flash mod)
  DEVICE_PACKAGES := kmod-mt76x2
  SUPPORTED_DEVICES += psg1218 psg1218a phicomm,psg1218a
endef
TARGET_DEVICES += phicomm_k2-32m

"""

def main() -> int:
    with open(MK, encoding='utf-8') as fh:
        src = fh.read()
    if 'phicomm_k2-32m' in src:
        print('phicomm_k2-32m: already registered')
        return 0
    anchor = 'define Device/phicomm_k2g'
    if anchor not in src:
        print('anchor not found: ' + anchor, file=sys.stderr)
        return 1
    src = src.replace(anchor, BLOCK + anchor, 1)
    with open(MK, 'w', encoding='utf-8') as fh:
        fh.write(src)
    print('phicomm_k2-32m: registered for 19.07')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
