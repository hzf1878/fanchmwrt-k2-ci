#!/usr/bin/env python3
r"""OpenWrt 19.07 (closedwifi) 构建修复：把 25.12 的 k2-32m DTS 适配到 19.07，并修 defconfig 阶段。

#110 失败现象：
    tmp/.config-package.in:132345: syntax error
    tmp/.config-package.in:132344: invalid option
    tmp/.config-package.in:137014: syntax error
    tmp/.config-package.in:137013: invalid option
    make[1]: *** [include/toplevel.mk:142: menuconfig] Error 1
    make: *** [include/toplevel.mk:97: .config] Error 2

根因（19.07 的 package-metadata.pl 有两个 bug，被 luci feed 触发）：

1. 在 19.07 的 package-metadata.pl 里 mconf_depends 的 vpackage 查表：
       my $vdep = $vpackage{$depend};
   `$depend` 此时已经带上了 `PACKAGE_` 前缀（由前面几行加上的），但 %vpackage 的 key
   是不带前缀的包名 → 查表永远失败 → 落到 else 分支又把前缀加一次，生成
   `depends on PACKAGE_PACKAGE_wpad-basic` 之类的垃圾行；
   并且当多个 variant 的依赖被拼成 `A||B||C||D` 后，还会被再次包一层前缀，
   最终产出 `depends on PACKAGE_hostapd-pkg||PACKAGE_wpad-...||` 这种**行尾悬空的 `||`**。
   19.07 的 kconfig 语法不支持行尾悬空 `||` → syntax error / invalid option，
   整个 `.config-package.in` 解析失败 → `make defconfig` / `menuconfig` 挂掉。

2. mconf_conflicts 在 `$depend` 上同样没有处理 `PACKAGE_` 前缀，冲突检查失效。

本脚本直接修补 19.07 的 scripts/package-metadata.pl（幂等）：

  a) mconf_depends 的 vpackage 查表同时兼容带/不带 `PACKAGE_` 前缀的 key，并把
     此前 autovivify 出来的空数组（`[]`）当作“查不到”；
  a2) 19.07 的 hostapd Makefile 用 `@$(subst $(space),||,PACKAGE_xxx ...)` 拼
     HOSTAPD_PROVIDERS/SUPPLICANT_PROVIDERS，末尾会残留一个 `||`
     （`wpad-wolfssl||`）—— 进入 mconf_depends 时先剥掉尾部 `||`，否则查不到
     vpackage、又拼一次前缀生成 PACKAGE_PACKAGE_wpad-wolfssl||；
  b) mconf_conflicts 的 `$depend` 同样剥掉 `PACKAGE_` 前缀再查 `%package`。

并补 19.07 缺的 K2 32M 板级支持（#110 之后 defconfig 能过、但编译阶段还会踩）：

  c) 19.07 没有 mt7620a_phicomm_k2x.dtsi（只有 fanchmwrt 25.12 有），
     我们拷过去的 MT7620A_PHICOMM_K2-32M.dts 里 `#include "mt7620a_phicomm_k2x.dtsi"`
     找不到 → 生成一份 19.07 风格（基于 PSG1218.dtsi 同款节点）的
     mt7620a_phicomm_k2x.dtsi（32M/16M 共用，fork 自 fanchmwrt 的 32M/16M dts 公共部分）；
  d) 19.07 的 base-files/etc/board.d/02_network 不认识 `phicomm,k2-32m`：
     补上 lan/wan 端口映射（与 k2g/psg1218 一致）和 MAC 偏移（factory 40/46）；
  e) 19.07 的 base-files/lib/ramips.sh 没有 `Phicomm K2 (32M flash mod)` 的 model 分支：
     补 *"K2-32M"* → name="k2-32m"，否则 board_name 为空 → 02_network 全不生效。

用法（在 openwrt 源码根目录，即 `cd openwrt` 后）：
    python3 ../scripts/fix_1907_k2.py
"""
import os
import re
import sys


def patch_package_metadata() -> int:
    """修 19.07 scripts/package-metadata.pl 的 vpackage 前缀查表 bug。"""
    f = 'scripts/package-metadata.pl'
    if not os.path.exists(f):
        print('  [skip] %s 不存在' % f)
        return 0
    with open(f, encoding='utf-8') as fh:
        s = fh.read()

    changed = 0

    # a) mconf_depends: vdep 查表要兼容带 PACKAGE_ 前缀的 key
    marker_a = '$vdep ||= $vpackage{substr($depend, 8)}'
    if marker_a in s:
        print('  package-metadata.pl: mconf_depends vpackage 查表已是修复态')
    else:
        old_a = '\t\t\tmy $vdep = $vpackage{$depend};\n'
        new_a = ('\t\t\tmy $vdep = $vpackage{$depend};\n'
                 '\t\t\t# 19.07 bug: 另一个分支先读过 $vpackage{$key}，把不存在的键 autovivify 成空数组 []，\n'
                 '\t\t\t# 于是 defined $vdep 为真、@$vdep 却是空 —— 后面 `if ($vdep)` 判真但 @vdeps 空 →\n'
                 '\t\t\t# $depend = shift @vdeps 变 undef → 到了 `$depend = "PACKAGE_$depend"` 时又拼一次前缀。\n'
                 '\t\t\t# 这里统一把“空数组”当查不到。\n'
                 '\t\t\t$vdep = undef if $vdep && !@$vdep;\n'
                 '\t\t\t# 19.07 bug: $depend 此时已带 PACKAGE_ 前缀（非 kmod 依赖），'
                 'vpackage 的 key 不带前缀 → 查不到 → 后面再拼一次前缀，'
                 '产出 PACKAGE_PACKAGE_x / 行尾悬空 || 的垃圾行，让 kconfig 语法错误。\n'
                 '\t\t\t' + marker_a + ' if $depend =~ /^PACKAGE_/;\n')
        n = s.count(old_a)
        if n:
            s = s.replace(old_a, new_a, 1)
            changed += 1
            print('  package-metadata.pl: mconf_depends vpackage 前缀查表修复')
        else:
            print('  package-metadata.pl: mconf_depends 未找到锚点')

    # a1c) hostapd 的 @...PACKAGE_wpad-wolfssl|| 末尾悬空 || 要先剥
    marker_a1c = '$depend =~ s/\\|+$//;'
    if marker_a1c in s:
        print('  package-metadata.pl: 尾部 || 清理已是修复态')
    else:
        old_a1c = '\t\t$depend =~ s/^([@\\+]+)// and $flags = $1;\n'
        new_a1c = ('\t\t$depend =~ s/^([@\\+]+)// and $flags = $1;\n'
                   '\t\t# 19.07 bug: hostapd 的 DEPENDS 用 `@$(subst $(space),||,PACKAGE_xxx PACKAGE_yyy)` 拼出的\n'
                   '\t\t# 列表末尾会残留一个 `||`（前缀被 `@` 吃掉后还剩 `wpad-wolfssl||`），\n'
                   '\t\t# vpackage 查不到这个带尾巴的 key，后面就会拼出 PACKAGE_PACKAGE_wpad-wolfssl||。\n'
                   '\t\t# 这里把尾部悬空的 `||` 去掉。\n'
                   '\t\t$depend =~ s/\\|+$//;\n')
        if old_a1c in s:
            s = s.replace(old_a1c, new_a1c, 1)
            changed += 1
            print('  package-metadata.pl: 尾部悬空 || 清理')
        else:
            print('  package-metadata.pl: 尾部 || 锚点未找到')

    # a2) else 分支（无 + 前缀的依赖，如 hostapd-utils 的 PACKAGE_wpad...）：
    #     同样要剥前缀查 vpackage，否则又拼一次 PACKAGE_ 前缀。
    marker_a2 = '$vdep ||= $vpackage{substr($depend, 8)} if $depend =~ /^PACKAGE_/;\n\t\t\tif ($vdep && @$vdep > 0)'
    if marker_a2 in s:
        print('  package-metadata.pl: mconf_depends else 分支已是修复态')
    else:
        old_a2 = ('\t\t\tmy $vdep = $vpackage{$depend};\n'
                  '\t\t\tif ($vdep && @$vdep > 0) {\n')
        new_a2 = ('\t\t\tmy $vdep = $vpackage{$depend};\n'
                  '\t\t\t$vdep = undef if $vdep && !@$vdep;\n'
                  '\t\t\t$vdep ||= $vpackage{substr($depend, 8)} if $depend =~ /^PACKAGE_/;\n'
                  '\t\t\tif ($vdep && @$vdep > 0) {\n')
        if old_a2 in s:
            s = s.replace(old_a2, new_a2, 1)
            changed += 1
            print('  package-metadata.pl: mconf_depends else 分支 vpackage 前缀查表修复')
        else:
            print('  package-metadata.pl: mconf_depends else 分支未找到锚点')

    # b) mconf_conflicts: 剥前缀再查 %package
    marker_b = 'foreach my $depend (@$depends) {\n\t\t$depend = substr($depend, 8)'
    if marker_b in s:
        print('  package-metadata.pl: mconf_conflicts 已是修复态')
    else:
        old_b = '\tforeach my $depend (@$depends) {\n\t\tnext unless $package{$depend};\n'
        new_b = ('\tforeach my $depend (@$depends) {\n'
                 '\t\t$depend = substr($depend, 8) if $depend =~ /^PACKAGE_/;\n'
                 '\t\tnext unless $package{$depend};\n')
        n = s.count(old_b)
        if n:
            s = s.replace(old_b, new_b, 1)
            changed += 1
            print('  package-metadata.pl: mconf_conflicts 前缀修复')
        else:
            print('  package-metadata.pl: mconf_conflicts 未找到锚点')

    if changed:
        with open(f, 'w', encoding='utf-8') as fh:
            fh.write(s)
    return changed


K2X_DTSI = r'''// SPDX-License-Identifier: GPL-2.0-or-later
/* Phicomm K2 (32M/16M flash mod) 公共 dtsi —— OpenWrt 19.07 版。
 *
 * fanchmwrt 25.12 的 mt7620a_phicomm_k2x.dtsi 在 19.07 里不存在；这里按
 * 19.07 的 PSG1218.dtsi 结构（mt7620a.dtsi + gpio0 + spi0 分区表 + pcie wmac）
 * 重建一份 32M/16M 共用的节点。分区大小由各自 dts 的 &partitions 覆盖。
 */
#include "mt7620a.dtsi"

#include <dt-bindings/gpio/gpio.h>
#include <dt-bindings/input/input.h>

/ {
	compatible = "phicomm,psg1218", "ralink,mt7620a-soc";

	keys {
		compatible = "gpio-keys-polled";
		poll-interval = <20>;

		reset {
			label = "reset";
			gpios = <&gpio0 1 GPIO_ACTIVE_LOW>;
			linux,code = <KEY_RESTART>;
		};
	};
};

&gpio0 {
	status = "okay";
};

&spi0 {
	status = "okay";

	m25p80@0 {
		compatible = "jedec,spi-nor";
		reg = <0>;
		spi-max-frequency = <10000000>;

		partitions {
			compatible = "fixed-partitions";
			#address-cells = <1>;
			#size-cells = <1>;

			partition@0 {
				label = "u-boot";
				reg = <0x0 0x30000>;
				read-only;
			};

			partition@30000 {
				label = "u-boot-env";
				reg = <0x30000 0x10000>;
				read-only;
			};

			factory: partition@40000 {
				label = "factory";
				reg = <0x40000 0x10000>;
				read-only;
			};

			partition@50000 {
				compatible = "denx,uimage";
				label = "firmware";
				reg = <0x50000 0x7b0000>;
			};
		};
	};
};

&pcie {
	status = "okay";
};

&pcie0 {
	mt76@0,0 {
		reg = <0x0000 0 0 0 0>;
		mediatek,mtd-eeprom = <&factory 0x8000>;
		ieee80211-freq-limit = <5000000 6000000>;
	};
};

&wmac {
	ralink,mtd-eeprom = <&factory 0>;
};
'''


def fix_dts() -> int:
    """19.07 缺 mt7620a_phicomm_k2x.dtsi：补一份（幂等）。"""
    dts_dir = 'target/linux/ramips/dts'
    dtsi = os.path.join(dts_dir, 'mt7620a_phicomm_k2x.dtsi')
    if not os.path.isdir(dts_dir):
        print('  [skip] %s 不存在（不是 ramips 源码树？）' % dts_dir)
        return 0
    if not os.path.exists(dtsi):
        with open(dtsi, 'w', encoding='utf-8') as fh:
            fh.write(K2X_DTSI)
        print('  dts: 新增 mt7620a_phicomm_k2x.dtsi（19.07 版）')
    else:
        print('  dts: mt7620a_phicomm_k2x.dtsi 已存在')

    # 32M dts 若已拷进来但 include 名不匹配（25.12 的 include 拼写），兜底核对
    dts32 = os.path.join(dts_dir, 'MT7620A_PHICOMM_K2-32M.dts')
    if os.path.exists(dts32):
        with open(dts32, encoding='utf-8') as fh:
            s = fh.read()
        if 'mt7620a_phicomm_k2x.dtsi' not in s:
            print('  dts: MT7620A_PHICOMM_K2-32M.dts 未 include k2x.dtsi（按原样保留）')
        else:
            print('  dts: MT7620A_PHICOMM_K2-32M.dts -> mt7620a_phicomm_k2x.dtsi OK')
    else:
        print('  dts: MT7620A_PHICOMM_K2-32M.dts 未就位（应在 Apply patches 步骤拷入）')
    return 0


BOARD_NETWORK_BLOCK = (
    '\tphicomm,k2-32m)\n'
    '\t\tucidef_add_switch "switch0" \\\n'
    '\t\t\t"0:lan:4" "1:lan:3" "2:lan:2" "3:lan:1" "5:wan" "6@eth0"\n'
    '\t\t;;\n'
)


def fix_board_network() -> int:
    """19.07 02_network 不认识 phicomm,k2-32m：补端口映射和 MAC。"""
    f = 'target/linux/ramips/base-files/etc/board.d/02_network'
    if not os.path.exists(f):
        print('  [skip] %s 不存在' % f)
        return 0
    with open(f, encoding='utf-8') as fh:
        s = fh.read()
    changed = 0

    # 1) 接口/端口映射：找 k2g 的块，在它前面加 k2-32m
    k2g = ('\tphicomm,k2g)\n'
           '\t\tucidef_add_switch "switch0" \\\n'
           '\t\t\t"0:lan:4" "1:lan:3" "2:lan:2" "3:lan:1" "5:wan" "6@eth0"\n'
           '\t\t;;\n')
    if 'phicomm,k2-32m)' not in s:
        if k2g in s:
            s = s.replace(k2g, BOARD_NETWORK_BLOCK + k2g, 1)
            changed += 1
            print('  02_network: 补 phicomm,k2-32m 端口映射')
        else:
            print('  02_network: 未找到 k2g 锚点，跳过端口映射')

    # 2) MAC 偏移：lan=factory 40 / wan=factory 46（与 k2g 相同）
    mac_anchor = ('\toy-0001|\\\n'
                  '\tphicomm,k2g)\n'
                  '\t\tlan_mac=$(mtd_get_mac_binary factory 40)\n'
                  '\t\twan_mac=$(mtd_get_mac_binary factory 46)\n'
                  '\t\t;;\n')
    mac_new = ('\toy-0001|\\\n'
               '\tphicomm,k2-32m|\\\n'
               '\tphicomm,k2g)\n'
               '\t\tlan_mac=$(mtd_get_mac_binary factory 40)\n'
               '\t\twan_mac=$(mtd_get_mac_binary factory 46)\n'
               '\t\t;;\n')
    if 'phicomm,k2-32m|' not in s:
        if mac_anchor in s:
            s = s.replace(mac_anchor, mac_new, 1)
            changed += 1
            print('  02_network: 补 phicomm,k2-32m MAC 偏移')
        else:
            print('  02_network: 未找到 k2g MAC 锚点，跳过')

    if changed:
        with open(f, 'w', encoding='utf-8') as fh:
            fh.write(s)
    return changed


def fix_ramips_sh() -> int:
    """19.07 ramips.sh 没有 K2-32M 的 model 分支：补上，否则 board_name 空。"""
    f = 'target/linux/ramips/base-files/lib/ramips.sh'
    if not os.path.exists(f):
        print('  [skip] %s 不存在' % f)
        return 0
    with open(f, encoding='utf-8') as fh:
        s = fh.read()
    if 'name="k2-32m"' in s or 'Phicomm K2 (32M flash mod)' in s:
        print('  ramips.sh: k2-32m 分支已存在')
        return 0
    km = '\t*"K2P")\n\t\tname="k2p"\n\t\t;;\n'
    new = ('\t*"K2P")\n\t\tname="k2p"\n\t\t;;\n'
           '\t*"K2 (32M flash mod)")\n'
           '\t\tname="k2-32m"\n'
           '\t\t;;\n')
    if km in s:
        s = s.replace(km, new, 1)
        with open(f, 'w', encoding='utf-8') as fh:
            fh.write(s)
        print('  ramips.sh: 补 Phicomm K2 (32M flash mod) -> k2-32m')
        return 1
    print('  ramips.sh: 未找到 K2P 锚点，跳过')
    return 0



def fix_mklibs_cxxstd() -> int:
    """19.07 的 host 工具 mklibs (C++ 动态异常规范) 在 g++>=11 默认 C++17 下编不过。

    错误：
      src/mklibs-readelf/elf.hpp:52:56: error: ISO C++17 does not allow
        dynamic exception specifications
        const section &get_section(unsigned int i) const throw (std::out_of_range)
    mklibs 0.1.35 用 `throw (...) ` 这种 C++98 写法；g++ 11 起默认 -std=gnu++17。

    修法关键点（踩过两次）：必须把 CXXFLAGS 放到 include host-build.mk **之后** ——
    19.07 的 include/host-build.mk 里 `HOST_MAKE_FLAGS =`（赋空）会清掉 include 之前
    追加的内容；且 HOST_MAKE_VARS（环境变量方式）会被 automake 生成的 Makefile 里的
    CXXFLAGS= 覆盖。所以要在 include 之后用 HOST_MAKE_FLAGS（make 命令行参数）：
        HOST_MAKE_FLAGS += CXXFLAGS="$(HOST_CFLAGS) -std=gnu++14"
    """
    f = 'tools/mklibs/Makefile'
    if not os.path.exists(f):
        print('  [skip] %s 不存在' % f)
        return 0
    with open(f, encoding='utf-8') as fh:
        s = fh.read()
    if '-std=gnu++14' in s and 'HOST_MAKE_FLAGS' in s and \
       s.find('-std=gnu++14') > s.find('include $(INCLUDE_DIR)/host-build.mk'):
        print('  mklibs: CXXFLAGS -std=gnu++14 已是修复态')
        return 0

    # 清掉旧版本可能留下的错误位置/错误写法
    if 'HOST_CXXFLAGS += -std=gnu++14' in s:
        s = re.sub(r'[^\n]*HOST_CXXFLAGS \+= -std=gnu\+\+14\n', '', s)
    if '-std=gnu++14' in s:
        # 去掉 include 之前的旧行
        s = re.sub(r'(?m)^(?!\s*#)[^\n]*-std=gnu\+\+14[^\n]*\n', '', s)

    anchor = 'include $(INCLUDE_DIR)/host-build.mk'
    if anchor not in s:
        print('  mklibs: 未找到 host-build.mk 锚点')
        return 0
    # 放在 include 之后（host-build.mk 里的 HOST_MAKE_FLAGS = 会清空之前的内容）
    s = s.replace(anchor,
                  anchor + '\n'
                  '# 19.07 mklibs 0.1.35 用 C++98 动态异常规范（throw (...)）；'
                  'g++>=11 默认 C++17 不允许。\n'
                  '# HOST_MAKE_VARS（环境变量）会被 automake Makefile 的 CXXFLAGS= 覆盖；'
                  'HOST_MAKE_FLAGS 是命令行参数、优先级最高。\n'
                  '# 必须放在 include host-build.mk 之后 —— host-build.mk 里有 '
                  '`HOST_MAKE_FLAGS =`（清空）会覆盖之前的值。\n'
                  'HOST_MAKE_FLAGS += CXXFLAGS="$(HOST_CFLAGS) -std=gnu++14"',
                  1)
    with open(f, 'w', encoding='utf-8') as fh:
        fh.write(s)
    print('  mklibs: include 之后追加 HOST_MAKE_FLAGS += CXXFLAGS="-O2 -std=gnu++14"')
    return 1


def fix_scons_python3() -> int:
    """19.07 的 host 工具 scons 3.0.5 的 pywrap.sh 只认 Python 2（runner 上没有）。

    #120 后续：Compile firmware 过了 mklibs / mpfr / flex 等，挂在 tools/scons：
      ./files/pywrap.sh .../setup.py install --prefix=...
      Unable to find a Python 2.x interpreter for executing .../setup.py install ...
      Makefile:35: .../stamp/.scons_installed] Error 1
      tools/scons/compile Error 2

    原因：19.07 tools/scons/files/pywrap.sh 里只循环找 python/python2/python2.7…
    有输出 "Python 2" 的解释器；Ubuntu 22.04 没有 python2。
    SCons 3.0.5 本身支持 Python 3.5+（README 写明），setup.py 也能用 py3 安装。

    修：给 pywrap.sh 加 python3 回退（找不到 python2 时 exec python3）。
    """
    f = 'tools/scons/files/pywrap.sh'
    if not os.path.exists(f):
        print('  [skip] %s 不存在' % f)
        return 0
    with open(f, encoding='utf-8') as fh:
        s = fh.read()
    if 'python3 fallback' in s:
        print('  scons: pywrap.sh python3 回退已是修复态')
        return 0
    old = 'echo "Unable to find a Python 2.x interpreter for executing ${arg1:+$arg1 }$@ !" >&2\nexit 1\n'
    new = ('# python3 fallback: runner(ubuntu-22.04) 没有 python2；SCons 3.0.5 支持 Python 3.5+\n'
           'for bin in python3 python3.10 python3.11 python3.12; do\n'
           '    case "$($bin -V 2>&1)" in\n'
           '        "Python 3"*) exec $bin $arg1 "$@" ;;\n'
           '    esac\n'
           'done\n'
           '\n'
           'echo "Unable to find a Python interpreter for executing ${arg1:+$arg1 }$@ !" >&2\n'
           'exit 1\n')
    if old not in s:
        print('  scons: pywrap.sh 未找到 Python 2 报错锚点')
        return 0
    s = s.replace(old, new, 1)
    with open(f, 'w', encoding='utf-8') as fh:
        fh.write(s)
    os.chmod(f, 0o755)
    print('  scons: pywrap.sh 加 python3 回退')
    return 1


def fix_squashfskit_fcommon() -> int:
    """19.07 的 host 工具 squashfskit-v4.14 在 gcc>=10 下链接失败（-fno-common 默认）。

    #121 后续：Compile firmware 过了 scons 之后挂在 tools/squashfskit4：
      /usr/bin/ld: read_fs.o:(.bss+0x0): multiple definition of `fwriter_buffer';
                      mksquashfs.o:(.bss+0x400bf0): first defined here
      /usr/bin/ld: ... multiple definition of `bwriter_buffer' ...
      collect2: error: ld returned 1 exit status
      make[4]: *** [Makefile:257: mksquashfs] Error 1
    gcc 10 起默认 -fno-common，squashfs-tools 4.14 的头文件里把这两个全局缓冲区
    定义（不是 extern）放进多个 .c → multiple definition。

    修：给 tools/squashfskit4/Makefile 的 EXTRA_CFLAGS 追加 -fcommon
    （squashfs-tools 的 Makefile 里 CFLAGS += $(EXTRA_CFLAGS)）。
    """
    f = 'tools/squashfskit4/Makefile'
    if not os.path.exists(f):
        print('  [skip] %s 不存在' % f)
        return 0
    with open(f, encoding='utf-8') as fh:
        s = fh.read()
    if '-fcommon' in s:
        print('  squashfskit4: -fcommon 已是修复态')
        return 0
    old = 'EXTRA_CFLAGS="-I$(STAGING_DIR_HOST)/include"'
    new = 'EXTRA_CFLAGS="-I$(STAGING_DIR_HOST)/include -fcommon"'
    if old not in s:
        print('  squashfskit4: 未找到 EXTRA_CFLAGS 锚点')
        return 0
    s = s.replace(old, new, 1)
    with open(f, 'w', encoding='utf-8') as fh:
        fh.write(s)
    print('  squashfskit4: EXTRA_CFLAGS += -fcommon')
    return 1


def fix_host_cflags_fcommon() -> int:
    """全局给 host 工具加 -fcommon：gcc>=10 默认 -fno-common，19.07 一堆
    host 工具（squashfskit4 的 fwriter_buffer/bwriter_buffer……）会
    multiple definition。19.07 上游没加（buildbot 用旧 gcc），我们在 runner
    上是新 gcc，干脆在 rules.mk 的 HOST_CFLAGS 里统一加 -fcommon。
    """
    f = 'rules.mk'
    if not os.path.exists(f):
        print('  [skip] %s 不存在' % f)
        return 0
    with open(f, encoding='utf-8') as fh:
        s = fh.read()
    if 'HOST_CFLAGS:=-O2 $(HOST_CPPFLAGS) -fcommon' in s or 'HOST_CFLAGS:=-O2 $(HOST_CPPFLAGS) -fcommon' in s:
        print('  rules.mk: HOST_CFLAGS -fcommon 已是修复态')
        return 0
    old = 'HOST_CFLAGS:=-O2 $(HOST_CPPFLAGS)\n'
    new = ('HOST_CFLAGS:=-O2 $(HOST_CPPFLAGS) -fcommon\n'
           '# ^ 19.07 原版是 HOST_CFLAGS:=-O2 $(HOST_CPPFLAGS)；gcc>=10 默认 -fno-common，'
           'squashfskit4 等 host 工具 multiple definition，这里统一加 -fcommon（gcc9 时代默认）。\n')
    if old not in s:
        print('  rules.mk: 未找到 HOST_CFLAGS 锚点')
        return 0
    s = s.replace(old, new, 1)
    with open(f, 'w', encoding='utf-8') as fh:
        fh.write(s)
    print('  rules.mk: HOST_CFLAGS += -fcommon（全局 host 工具）')
    return 1


def fix_wireless_regdb_python3() -> int:
    """19.07 的 package/firmware/wireless-regdb 用 $(STAGING_DIR_HOST)/bin/python 跑 db2fw.py。

    #122 后续：tools 全过（mklibs/scons/squashfskit4 都过了），进 package 编译阶段挂在
    package/firmware/wireless-regdb：
      $(STAGING_DIR_HOST)/bin/python .../db2fw.py .../regulatory.db .../db.txt
      sh: line 1: .../staging_dir/host/bin/python: No such file or directory
      Makefile:34: .../.built] Error 127

    根因：19.07 的 include/prereq.mk 有 CleanupPython3：如果
    staging_dir/host/bin/python 是 Python 3，就把它 rm 掉（19.07 假设 host
    python 必须是 Python 2）。runner 上是 python3 → 被删了。
    而 wireless-regdb 2019.06.03 的 db2fw.py 本身是 py3 兼容的
    （已带 upstream `regdb: fix compatibility with python2` 补丁，两种都支持）。

    修：把该 Makefile 里 $(STAGING_DIR_HOST)/bin/$(PYTHON) 换成系统 python3。
    """
    f = 'package/firmware/wireless-regdb/Makefile'
    if not os.path.exists(f):
        print('  [skip] %s 不存在' % f)
        return 0
    with open(f, encoding='utf-8') as fh:
        s = fh.read()
    old = '$(STAGING_DIR_HOST)/bin/$(PYTHON)'
    if old not in s:
        if 'python3' in s:
            print('  wireless-regdb: python3 已是修复态')
        else:
            print('  wireless-regdb: 未找到 $(STAGING_DIR_HOST)/bin/$(PYTHON)')
        return 0
    s = s.replace(old, 'python3', 1)
    with open(f, 'w', encoding='utf-8') as fh:
        fh.write(s)
    print('  wireless-regdb: $(STAGING_DIR_HOST)/bin/$(PYTHON) -> python3')
    return 1


def fix_1907_ipkg_provides_order() -> int:
    """#123 失败：wpad-basic is missing dependencies for the following libraries: libnl-tiny.so

    背景：19.07 的并行 make（make -j$(nproc)）没有保证“依赖包的 .provides 先生成”。
    include/package-ipkg.mk 里：
        $(PKG_INFO_DIR)/$(1).provides $$(IPKG_$(1)): $(STAMP_BUILT) $(INCLUDE_DIR)/package-ipkg.mk
    这个 recipe 会 cat 每个 IDEPEND 的 .provides 来合并出 wpad-basic.provides。
    并行构建时 wpad-basic 可能先于 libnl-tiny 的 recipe 运行 → libnl-tiny.provides
    还不存在（19.07 的 find_library_dependencies 只对带 ABI_VERSION 的包生成
    .version 顺序依赖，libnl-tiny 没有 ABI_VERSION）→ wpad-basic.provides 缺
    libnl-tiny.so → CheckDependencies 报 missing → Error 1。
    随后 `make -j1 V=s` 重试也不会重生成 provides（文件已存在、比 STAMP_BUILT 新）。

    修：给这个 recipe 的 prerequisites 加 IDEPEND 的 .provides 依赖：
        $$(patsubst %,$(PKG_INFO_DIR)/%.provides,$$(IDEPEND_$(1)))
    这样 make 会等依赖包的 provides 文件（它又依赖该包的 STAMP_BUILT）生成，
    并行顺序自然正确。
    """
    f = 'include/package-ipkg.mk'
    if not os.path.exists(f):
        print('  [skip] %s 不存在' % f)
        return 0
    with open(f, encoding='utf-8') as fh:
        s = fh.read()
    if '$$(patsubst %,$(PKG_INFO_DIR)/%.provides,$$(IDEPEND_$(1)))\n' in s and '$(INCLUDE_DIR)/package-ipkg.mk $$(patsubst' in s:
        print('  package-ipkg.mk: provides 依赖顺序已是修复态')
        return 0
    anchor = '    $(PKG_INFO_DIR)/$(1).provides $$(IPKG_$(1)): $(STAMP_BUILT) $(INCLUDE_DIR)/package-ipkg.mk\n'
    if anchor not in s:
        print('  package-ipkg.mk: 未找到 provides recipe 锚点')
        return 0
    new = ('    # 19.07: 并行 make 下要保证依赖包的 .provides 先生成（wpad-basic missing libnl-tiny.so）\n'
           '    $(PKG_INFO_DIR)/$(1).provides $$(IPKG_$(1)): $(STAMP_BUILT) $(INCLUDE_DIR)/package-ipkg.mk '
           '$$(patsubst %,$(PKG_INFO_DIR)/%.provides,$$(IDEPEND_$(1)))\n')
    s = s.replace(anchor, new, 1)
    with open(f, 'w', encoding='utf-8') as fh:
        fh.write(s)
    print('  package-ipkg.mk: provides recipe 加 IDEPEND .provides 依赖（修并行顺序）')
    return 1

def main() -> int:
    print('=== fix_1907_k2：19.07 package-metadata 前缀 bug + K2 32M 板级支持 ===')
    patch_package_metadata()
    fix_dts()
    fix_board_network()
    fix_ramips_sh()
    fix_mklibs_cxxstd()
    fix_scons_python3()
    fix_squashfskit_fcommon()
    fix_host_cflags_fcommon()
    fix_wireless_regdb_python3()
    fix_1907_ipkg_provides_order()
    print('=== fix_1907_k2 done ===')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
