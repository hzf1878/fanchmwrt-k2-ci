#!/usr/bin/env python3
"""按单项开关配置 K2 固件的可选组件。

每一项都可以独立开关，互不影响：

    ttyd      Web 终端            luci-app-ttyd + ttyd
    wol       网络唤醒            luci-app-wol + etherwake
    wifischedule  WiFi 定时开关   luci-app-wifischedule + wifischedule
    advreboot 一键进 Breed        luci-app-advanced-reboot
    upnp      内网端口自动映射    luci-app-upnp + miniupnpd-nftables
    filebrowser 文件管理          luci-app-filebrowser

用法：
    python3 configure_tools.py ttyd enable
    python3 configure_tools.py upnp disable
    python3 configure_tools.py           # 查看全部项目
"""
import sys

# 每项：luci 界面包 + 后端包
ITEMS = {
    'ttyd': {
        'desc': 'Web 终端',
        'luci': ['luci-app-ttyd'],
        'pkgs': ['ttyd'],
        'off': [],
    },
    'wol': {
        'desc': '网络唤醒 WOL',
        'luci': ['luci-app-wol'],
        'pkgs': ['etherwake'],
        'off': [],
    },
    'wifischedule': {
        'desc': 'WiFi 定时开关',
        'luci': ['luci-app-wifischedule'],
        'pkgs': ['wifischedule'],
        'off': [],
    },
    'advreboot': {
        'desc': '一键重启进 Breed',
        'luci': ['luci-app-advanced-reboot'],
        'pkgs': [],
        'off': [],
    },
    'upnp': {
        'desc': 'UPnP 端口映射',
        'luci': ['luci-app-upnp'],
        # miniupnpd 有 iptables / nftables 两个变体，固件用 firewall4，
        # 必须选 nftables 版，否则会和 ssr-plus 一样出现文件冲突。
        'pkgs': ['miniupnpd-nftables', 'rpcd-mod-ucode'],
        'off': ['miniupnpd-iptables'],
    },
    'filebrowser': {
        'desc': 'FileBrowser 文件管理',
        'luci': ['luci-app-filebrowser'],
        'pkgs': [],
        'off': [],
    },
    'ftp': {
        'desc': 'FTP 共享 vsftpd',
        'luci': ['luci-app-vsftpd'],
        'pkgs': ['vsftpd'],
        'off': [],
    },
    # ---- TCP 拥塞控制算法（按需组合，可多选）----
    # 注意：拥塞控制只作用于路由器自己发起的 TCP 连接（apk 更新、订阅拉取、
    # NTP、挂 U 盘跑下载等）。手机/电脑经 K2 转发的流量不受影响 —— 那些连接
    # 的窗口与拥塞判断在两端设备上完成。所以这些算法对日常上网速度没有作用。
    #
    # CONFIG_TCP_CONG_ADVANCED 在 immortalwrt generic config 里本来就是 y，
    # 这里只需要按需打开具体算法的 Kconfig。
    'loop': {
        'desc': 'Loop 设备支持',
        # kmod-loop 提供 loop.ko，让普通文件可以挂成块设备（losetup / mount -o loop）。
        # 上游 generic config 里 CONFIG_BLK_DEV_LOOP 是 not set，所以默认固件没有。
        # 典型用途：在 U 盘上放一个 ext4 镜像当安装目录，跑那些塞不进 flash
        # 的大体积程序（如 openlist 142MiB）。exFAT 本身不支持符号链接和
        # 权限位，apk 装不进去，必须走这个方式。
        # 注意：还需要 losetup 命令，由 busybox 提供，默认已编入。
        'luci': [],
        # kmod-loop 提供内核支持（loop.ko），losetup 提供用户态命令。
        # 两个缺一不可：busybox 的 losetup applet 默认没开
        #（BUSYBOX_DEFAULT_LOSETUP=n，设备上实测 applet not found），
        # 所以单独装 util-linux 的 losetup 包，不去改 busybox 配置。
        'pkgs': ['kmod-loop', 'losetup'],
        'off': [],
    },
    'sqm': {
        'desc': 'SQM 智能队列管理（CAKE）',
        # 解决 bufferbloat（下行跑满时延迟飙升）。和 QoS 不同，它不分类
        # 流量，只按连接流公平排队 + 主动控延迟，配置只要填上下行带宽。
        #
        # 依赖（sqm-scripts Makefile 的 DEPENDS）：
        #   +tc +ip +kmod-sched-cake +kmod-ifb +iptables +iptables-mod-ipopt
        # 其中 tc/ip 由固件里的 tc-tiny / ip-tiny 提供，kmod-sched-cake
        # 和 kmod-ifb 在 with_bbr 时已经编入（kmod-sched 带的 sch_fq）。
        # 这里显式列出可见的依赖包，避免 defconfig 因依赖缺失静默丢包
        #（#77 的 luci-app-store 和 #79 的 lighttpd-mod-authn_file 都栽在这）。
        #
        # 注意：SQM 会接管接口的 root qdisc，和 with_bbr 的 fq 互斥 ——
        # 两者的 tcp-fq 脚本都写 root qdisc，只能有一个生效。
        # 同时勾选时由 build.yml 里的检查拦截并给出提示。
        'luci': ['luci-app-sqm'],
        'pkgs': ['sqm-scripts', 'kmod-sched-cake', 'kmod-ifb',
                 'iptables', 'iptables-mod-ipopt'],
        'off': [],
    },
    'qosmate': {
        'desc': 'QoSmate 流量管理（nftables 分类 + CAKE/HFSC/HTB）',
        # 比 SQM 更强：可按 DSCP/端口/IP 分类给游戏等打优先级。
        # 但 CPU 开销更高（要跑 nftables 分类规则），K2 的 580MHz 单核吃力。
        # 和 sqm 二选一（由 build.yml 的 qos_engine 参数保证）。
        # 和 with_bbr 的 fq 互斥（root qdisc 只能有一个）。
        #
        # 依赖来自 qosmate 初始化脚本的 REQUIRED_PACKAGES：
        #   kmod-sched ip-full kmod-veth tc-full kmod-netem kmod-sched-ctinfo
        #   kmod-ifb kmod-sched-cake kmod-sched-red luci-lib-jsonc lua jq
        #   coreutils-sleep
        # 其中 ip-full / kmod-ifb / kmod-sched-cake / luci-lib-jsonc / lua
        # 已经随其他选项或默认编入，这里仍全列，避免依赖缺失被 defconfig 丢。
        'luci': ['luci-app-qosmate'],
        'pkgs': ['qosmate',
                 'kmod-sched', 'kmod-veth', 'kmod-netem', 'kmod-sched-ctinfo',
                 'kmod-sched-red', 'kmod-sched-cake', 'kmod-ifb', 'tc-full',
                 'ip-full', 'luci-lib-jsonc', 'lua', 'jq', 'coreutils-sleep'],
        # tc-full 与固件默认的 tc-tiny 互斥（apk: tc-full conflicts tc-tiny），
        # 不显式关掉 tc-tiny 会在 package/install 阶段整包安装失败（#97）。 
        'off': ['tc-tiny'],
    },
    'mwan3': {
        'desc': 'MWAN3 多线负载均衡（含多拨）',
        # 多线（多 WAN / 多拨）负载均衡与故障切换，配合 LuCI 界面。
        # 「多拨」(syncdial) 其实是 luci-app-syncdial：用 macvlan 在 WAN 上
        # 造虚拟网卡、各自 PPPoE，再交给 mwan3 分流。所以这个开关一并带上。
        #
        # 依赖来自 mwan3 Makefile 的 DEPENDS：
        #   ip ipset iptables ip6tables iptables-mod-conntrack-extra
        #   iptables-mod-ipopt rpcd-mod-ucode jshn
        # 其中 ip/iptables/jshn 等固件默认已有，这里仍全列（避免依赖缺失
        # 被 make defconfig 整行丢弃 —— 之前踩过 luci-app-store、
        # lighttpd-mod-authn_file 两次）。
        #
        # 注：多拨只对有线上游（PPPoE）有意义。这台 K2 用无线中继
        #（phy0-sta0）时 mwan3 用不上（只有一个上游），但不影响编进去。
        'luci': ['luci-app-mwan3', 'luci-app-syncdial'],
        'pkgs': ['mwan3', 'ipset', 'iptables',
                 'iptables-mod-conntrack-extra', 'iptables-mod-ipopt',
                 'kmod-macvlan', 'rpcd-mod-ucode', 'jshn'],
        'off': [],
    },
    'bbr': {
        'desc': 'BBR 拥塞控制',
        # kmod-tcp-bbr 提供 tcp_bbr.ko，并自带 /etc/sysctl.d/12-tcp-bbr.conf
        # 把 net.ipv4.tcp_congestion_control 切成 bbr。
        # kmod-sched 提供 CONFIG_NET_SCH_FQ（fq 队列），BBR 靠它做 pacing；
        # 6.12 内核虽内置 pacing 兜底，但装上 fq 才是官方推荐配置。
        'luci': [],
        'pkgs': ['kmod-tcp-bbr', 'kmod-sched'],
        'off': [],
    },
    'hybla': {
        'desc': 'Hybla 拥塞控制（高延迟/卫星链路优化）',
        'luci': [],
        'pkgs': ['kmod-tcp-hybla'],
        'off': [],
    },
    'scalable': {
        'desc': 'Scalable 拥塞控制（高带宽大窗口优化）',
        'luci': [],
        'pkgs': ['kmod-tcp-scalable'],
        'off': [],
    },
    'webdav': {
        'desc': 'WebDAV 共享（lighttpd）',
        # lighttpd 的 WebDAV 方案，把 U 盘/指定目录挂成 WebDAV 共享。
        # 四个包缺一不可：
        #   lighttpd             主程序（mod_alias / mod_setenv 等编在里面）
        #   lighttpd-mod-webdav   mod_webdav.so，WebDAV 协议实现
        #   lighttpd-mod-authn_file 明文用户文件认证
        #   lighttpd-mod-alias   提供 conf.d/30-alias.conf（模块本体在 lighttpd 内）
        # 实测(config.d 选 8080 端口避开 uhttpd 的 80)：
        # PROPFIND 207 / PUT 201 / GET 200 / DELETE 204 全部通过。
        # 注意：认证文件必须 chgrp www-data + chmod 640，
        # lighttpd 以 http 用户运行，600 root:root 会读不到导致 401。
        'luci': [],
        # lighttpd-mod-authn_file 依赖 lighttpd-mod-auth，必须显式选中，
        # 否则 make defconfig 会因依赖不可满足把 authn_file 整个丢弃 ——
        # 和 iStore 的 luci-app-store 是同一类问题（config.buildinfo 里整行消失）。
        'pkgs': ['lighttpd', 'lighttpd-mod-webdav', 'lighttpd-mod-auth',
                 'lighttpd-mod-authn_file', 'lighttpd-mod-alias'],
        'off': [],
    },
    'maofan': {
        'desc': 'MaoFan 猫点饭主题 + 仪表盘',
        # 源码由 build.yml 的 "Add MaoFan theme" 步骤注入到 package/maofan/，
        # 四个包缺一不可：data 是采集器，stun 是 NAT 探测，theme 是界面，
        # app 是仪表盘。ucode 系依赖在 25.12 固件里已默认包含。
        'luci': ['luci-theme-maofan', 'luci-app-maofan'],
        'pkgs': ['maofan-data', 'maofan-stun'],
        'off': [],
    },
}

# 兼容旧参数名
ALIASES = {
    'tools': None,    # 展开成 4 个
    'extras': None,   # 展开成 2 个
}
LEGACY = {
    'tools': ['ttyd', 'wol', 'wifischedule', 'advreboot'],
    'extras': ['upnp', 'filebrowser'],
}


def set_option(config: str, name: str, value: bool) -> str:
    key = f'CONFIG_{name}'
    out = [
        ln for ln in config.splitlines()
        if not (ln.startswith(key + '=') or ln.startswith(f'# {key} is not set'))
    ]
    out.append(f'{key}=y' if value else f'# {key} is not set')
    return '\n'.join(out) + '\n'


def expand(name: str):
    if name in LEGACY:
        result = []
        for item in LEGACY[name]:
            result.extend(expand(item))
        return result
    if name not in ITEMS:
        return []
    return [name]


def configure(names, enable: bool) -> None:
    with open('.config', encoding='utf-8') as fh:
        cfg = fh.read()

    done = []
    for name in names:
        spec = ITEMS[name]
        for pkg in spec['luci'] + spec['pkgs']:
            cfg = set_option(cfg, f'PACKAGE_{pkg}', enable)
        for pkg in spec['off']:
            cfg = set_option(cfg, f'PACKAGE_{pkg}', False)
        done.append(name)

    with open('.config', 'w', encoding='utf-8') as fh:
        fh.write(cfg)

    state = 'enabled' if enable else 'disabled'
    for name in done:
        spec = ITEMS[name]
        print(f"{name}: {state}  ({spec['desc']})")
        for pkg in spec['luci'] + spec['pkgs']:
            print(f'    {pkg}')


def main() -> int:
    if len(sys.argv) == 1:
        print('可配置项：')
        for k, v in ITEMS.items():
            print(f'  {k:12s} {v["desc"]}')
        return 0

    if len(sys.argv) != 3 or sys.argv[2] not in ('enable', 'disable'):
        print(__doc__, file=sys.stderr)
        return 2

    names = expand(sys.argv[1])
    if not names:
        print(f'unknown item: {sys.argv[1]}', file=sys.stderr)
        return 2

    configure(names, sys.argv[2] == 'enable')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
