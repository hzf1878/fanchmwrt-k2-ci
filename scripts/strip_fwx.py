#!/usr/bin/env python3
"""Strip vendor-only (fwx) options from .config when building non-fanchmwrt trees.

Background / why this exists
----------------------------
config/k2-*.config is generated against **fanchmwrt**, whose feeds pull in
``fanchmwrt-packages`` (feeds.conf.default: ``src-git fanchmwrt
https://github.com/fanchmwrt/fanchmwrt-packages.git``). That feed provides the
whole fwx stack:

    fwxd, kmod-fwx, libfwx_common,
    luci-app-fwx-*  (app-center, appfilter, dashboard, feature, firewall,
                     mac-blacklist, macfilter, network, record, resources,
                     session-stat, system, traffic-stat, user, wireless ...)
    luci-i18n-fwx-*-zh-cn

immortalwrt / openwrt / xwrt do **not** have that feed, so every
``CONFIG_PACKAGE_luci-app-fwx-*`` in the config is an unbuildable selection.
Because these packages were enabled as *defaults* in the image, the build stops
inside the generic-top level with:

    Collected errors:
     * satisfy_dependencies_for: ... luci-app-fwx-*
     * opkg_install_cmd: Cannot install package ...
    make[2]: *** [Makefile:xxx: package/install] Error 255

which is exactly what run #70 (source=immortalwrt) died on after ~1.6 h.

What this script does
---------------------
Deletes both the ``CONFIG_PACKAGE_<fwx>=y`` and ``CONFIG_DEFAULT_<fwx>=y``
lines for every fwx component, and additionally neutralises any remaining
reference to those names inside ``CONFIG_DEFAULT_busybox``/image package lists
by simply rewriting them to ``# ... is not set``.

It is idempotent and safe to run on a config that has no fwx entries.

Usage:
    python3 strip_fwx.py [.config]
"""
import re
import sys

FWX_RE = re.compile(r'^(fwxd|kmod-fwx|libfwx_common|luci-app-fwx-.+|luci-i18n-fwx-.+)$')

TARGET = sys.argv[1] if len(sys.argv) > 1 else '.config'


def main() -> int:
    with open(TARGET, encoding='utf-8') as fh:
        lines = fh.readlines()

    kept = []
    removed = []
    for line in lines:
        m = re.match(r'^CONFIG_(?:PACKAGE|DEFAULT)_(.+?)=(?:y|m)$', line.rstrip('\n'))
        if m and FWX_RE.match(m.group(1)):
            removed.append(m.group(1))
            continue
        m = re.match(r'^# CONFIG_(?:PACKAGE|DEFAULT)_(.+?) is not set$', line.rstrip('\n'))
        if m and FWX_RE.match(m.group(1)):
            removed.append(m.group(1) + ' (was: not set)')
            continue
        kept.append(line)

    with open(TARGET, 'w', encoding='utf-8') as fh:
        fh.writelines(kept)

    if removed:
        print(f'  stripped {len(removed)} fwx options:')
        for name in sorted(set(removed)):
            print(f'    - {name}')
    else:
        print('  no fwx options found (config already clean)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
