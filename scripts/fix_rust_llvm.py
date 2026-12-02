#!/usr/bin/env python3
"""Disable `download-ci-llvm` in the host rust package.

Why
---
feeds/packages/lang/rust/Makefile hardcodes:

    --set=llvm.download-ci-llvm=true

while its Host/Compile target runs x.py with ``--ci false``. Those two flags
contradict each other: with ``--ci false`` bootstrap will not look up CI
artifacts, but download-ci-llvm still tries to fetch a prebuilt LLVM from

    https://ci-artifacts.rust-lang.org/rustc-builds/<commit>/rust-dev-<ver>-<host>.tar.xz

For rust 1.96.0 that URL returns **404** (the CI build was pruned / never
published), so bootstrap gives up:

    curl: (22) The requested URL returned error: 404
    ERROR: failed to download llvm from ci

and the whole build dies with::

    ERROR: package/feeds/packages/rust [host] failed to build.
    make[2]: *** [package/Makefile:186: package/feeds/packages/rust/host/compile] Error 1

This is run #72's failure.

What it does
------------
Rewrites ``--set=llvm.download-ci-llvm=true`` to ``=false`` so LLVM is built
from source as part of the rust build (slower, but self-contained and does not
depend on a pruned CDN path).

Idempotent: if the line is already ``false`` or the file is missing, it exits 0.

Usage (run from the OpenWrt source root):
    python3 fix_rust_llvm.py
"""
import sys

MK = 'feeds/packages/lang/rust/Makefile'
OLD = '--set=llvm.download-ci-llvm=true'
NEW = '--set=llvm.download-ci-llvm=false'


def main() -> int:
    try:
        with open(MK, encoding='utf-8') as fh:
            src = fh.read()
    except FileNotFoundError:
        print(f'  {MK} not found (rust feed absent) -- nothing to do')
        return 0

    if NEW in src:
        print(f'  {MK}: download-ci-llvm already false, skipping')
        return 0

    if OLD not in src:
        print(f'  WARNING: neither true nor false form found in {MK}', file=sys.stderr)
        return 0

    with open(MK, 'w', encoding='utf-8') as fh:
        fh.write(src.replace(OLD, NEW, 1))

    print(f'  {MK}: download-ci-llvm true -> false')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
