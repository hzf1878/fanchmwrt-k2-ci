#!/usr/bin/env python3
r"""OpenWrt 19.07 在 GitHub runner（新 gcc / 没有 Python 2）上过 prereq 检查。

#109 失败信息：
    Build dependency: Please install the GNU C Compiler (gcc) 4.8 or later
    Build dependency: Please install the GNU C++ Compiler (g++ 4.8 or later
    Build dependency: Please install Python 2.x

原因：19.07 的 include/prereq-build.mk：
  - gcc/g++ 检查用 `gcc -dumpversion | grep -E '^(4\.[8-9]|[5-9]\.?)'`，只认 4.x-9.x
    的主版本；runner 上是 gcc 11/13/14，匹配不了。
  - python 检查只认 `python2.7`/`python2`/`python` 输出 "Python 2"，runner 没有 Python 2。

这里（幂等）：
  - 把两个 dumpversion 的 grep 正则放宽到 10 以上（10-19）；
  - 删掉 SetupHostCommand(python, ...) 那一段 python2 强制检查。
    （19.07 构建里唯一会用到 python 的是 dl_github_archive.py，它有
    `|| rawgit` 的 git 回退；staging_dir/host/bin/python 也只是
    prereq.mk 里 CleanupPython3 要清理的 python3 链接，不影响编译。）

用法（在 OpenWrt 源码根目录）：
    python3 ../scripts/fix_1907_prereq.py
"""
import re

F = 'include/prereq-build.mk'
OLD_RE = "grep -E '^(4\\.[8-9]|[5-9]\\.?)'"
NEW_RE = "grep -E '^(4\\.[8-9]|[5-9]\\.?|1[0-9])'"


def main() -> int:
    with open(F, encoding='utf-8') as fh:
        s = fh.read()
    n = s.count(OLD_RE)
    if n:
        s = s.replace(OLD_RE, NEW_RE)
        print('  prereq-build.mk: gcc/g++ version regex relaxed (%d places)' % n)
    else:
        print('  prereq-build.mk: gcc regex already relaxed or not found')

    pat = re.compile(r'\$\(eval \$\(call SetupHostCommand,python,[^\n]*\n(?:[^\n]*\n)*?[^\n]*\)\)\n')
    m = pat.search(s)
    if m:
        s = pat.sub('', s, count=1)
        print('  prereq-build.mk: removed Python 2 required check')
    else:
        print('  prereq-build.mk: python check not found (already removed?)')

    with open(F, 'w', encoding='utf-8') as fh:
        fh.write(s)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
