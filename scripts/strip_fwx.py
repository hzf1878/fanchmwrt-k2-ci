#!/usr/bin/env python3
"""Strip vendor-only (fanchmwrt) options from .config for non-fanchmwrt trees.

Why this exists
---------------
config/k2-*.config is generated against **fanchmwrt**, which carries components
that exist nowhere else. immortalwrt / openwrt / xwrt do not ship them, so every
selection below is an unbuildable package choice and the build dies in
``package/install`` with ``Cannot install package ...`` + ``Error 255``:

  fwx stack      fwxd, kmod-fwx, libfwx_common, luci-app-fwx-*,
                 luci-i18n-fwx-*            (feed fanchmwrt-packages)
  vendor theme   luci-theme-fanchmwrt      (vendor luci fork, not in any feed)

Run history
-----------
  #70 (6e0733a)  failed after 1h39m -- only fwx was known then
  #71 (08acd39)  failed after 1h25m -- fwx stripped OK, but luci-theme-fanchmwrt
                 was still selected, so the build progressed further and died
                 on the next missing vendor package

That is why this script covers the *whole* vendor namespace, not just fwx.

What it does
------------
Removes every ``CONFIG_PACKAGE_<vendor>=y`` / ``CONFIG_DEFAULT_<vendor>=y``
line for the vendor-only names below, and drops any matching ``is not set``
line too. Idempotent: running it twice is a no-op.

Usage:
    python3 strip_fwx.py [.config]
"""
import re
import sys

# Packages that only exist in fanchmwrt's own feeds / luci fork.
VENDOR_RE = re.compile(
    r'^(?:'
    r'fwxd'
    r'|kmod-fwx'
    r'|libfwx_common'
    r'|luci-app-fwx-.+'
    r'|luci-i18n-fwx-.+'
    r'|luci-theme-fanchmwrt'
    r')$'
)

TARGET = sys.argv[1] if len(sys.argv) > 1 else '.config'

SET_RE = re.compile(r'^CONFIG_(?:PACKAGE|DEFAULT)_(.+?)=(?:y|m)$')
UNSET_RE = re.compile(r'^# CONFIG_(?:PACKAGE|DEFAULT)_(.+?) is not set$')

# CONFIG_FEED_fanchmwrt=y declares a feed that only exists in fanchmwrt's
# feeds.conf.default; leaving it set makes the build warn about a missing feed.
FEED_RE = re.compile(r'^CONFIG_FEED_fanchmwrt=')


def main() -> int:
    with open(TARGET, encoding='utf-8') as fh:
        lines = fh.readlines()

    kept = []
    removed = []
    for line in lines:
        stripped = line.rstrip('\n')
        if FEED_RE.match(stripped):
            removed.append('CONFIG_FEED_fanchmwrt')
            continue
        m = SET_RE.match(stripped) or UNSET_RE.match(stripped)
        if m and VENDOR_RE.match(m.group(1)):
            removed.append(m.group(1))
            continue
        kept.append(line)

    with open(TARGET, 'w', encoding='utf-8') as fh:
        fh.writelines(kept)

    if removed:
        print(f'  stripped {len(removed)} vendor-only options:')
        for name in sorted(set(removed)):
            print(f'    - {name}')
    else:
        print('  no vendor-only options found (config already clean)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
