# FanchmWrt K2 云编译

斐讯 K2（MT7620A + MT7612E）的 FanchmWrt 固件云端编译配置，基于上游
[fanchmwrt/fanchmwrt](https://github.com/fanchmwrt/fanchmwrt) 源码
（分支 `fanchmwrt-25.12.6`）。

本仓库只存放**编译配置、补丁和 workflow**，不含源码。每次编译从上游拉取，
本地 12GB 的源码树不进仓库。

## Fork 使用

1. 点右上角 **Fork** → **Create fork**
2. 进入你自己的 fork → **Settings → Actions → General**
3. 选择 **Allow all actions and reusable workflows**，点 **Save**
   （fork 出来的仓库 Actions 默认关闭，不开启的话看不到 Run workflow 按钮）
4. 进入 **Actions** → **编译斐讯 K2 固件** → **Run workflow**

注意：fork 后缓存为空，第一次编译是冷启动（约 85 分钟），第二次起才会快。

## 支持的设备

| 配置 | 设备 | Flash | 芯片 | 可写区 |
|---|---|---|---|---|
| `k2-8m` | Phicomm K2 v22.4 or older | 8MB | 原装 W25Q64 | 约 320KB |
| `k2-16m` | Phicomm K2 (16M flash mod) | 16MB | W25Q128 | 约 4.7MB |
| `k2-32m` | Phicomm K2 (32M flash mod) | 32MB | W25Q256 | 约 20.7MB |

16M / 32M 是换芯片后的自定义变体，需要改分区表，对应 DTS 见 `patches/`。
前提是使用 **Breed** 作为 bootloader —— 原厂 U-Boot 对大容量芯片支持不可靠。

## 编译参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `device` | `k2-8m` | 目标设备：`k2-8m` / `k2-16m` / `k2-32m` |
| `use_cache` | 开 | dl 源码包 + ccache 总开关，省约 55 分钟 |
| `use_ccache` | 开 | 单独控制 ccache（依赖 use_cache） |
| `with_xray` | 关 | 加入 xray-core（trojan/VMess/VLESS/SS，约 3.5MB） |
| `with_ssrplus` | 关 | 加入 luci-app-ssr-plus 图形界面（约 9MB） |
| `with_ss_full` | 关 | 额外加入 SS/SSR 内核（约 7MB，仅 32M） |
| `keep_sfe` | 关 | 保留 SFE 加速。与 TPROXY 冲突且无法排除，跑代理必须关闭 |
| `with_hnat` | 关 | 加入 fastnat 加速面板（软件快速路径） |
| `with_ttyd` | 关 | Web 终端 ttyd（约 470KB） |
| `with_wol` | 关 | 网络唤醒 WOL（约 18KB） |
| `with_wifischedule` | 关 | WiFi 定时开关（约 6KB） |
| `with_advreboot` | 关 | 一键重启进 Breed（免按复位键，约 13KB） |
| `with_upnp` | 关 | UPnP 端口自动映射（约 160KB） |
| `with_filebrowser` | 关 | FileBrowser 文件管理（仅界面，约 1KB，无二进制） |
| `with_ftp` | 关 | FTP 共享 vsftpd（约 145KB，共享 U 盘用） |
| `with_usb` | 关 | 启用 USB 2.0（仅限焊接了 USB 口的改装机，约 1MB） |
| `with_exfat` | 关 | exFAT 支持（约 152KB）。依赖 `with_usb`，未开 USB 时自动忽略 |
| `with_ntfs` | 关 | NTFS 支持（约 1.18MB，内核 ntfs3）。依赖 `with_usb`，未开 USB 时自动忽略 |
| `with_loop` | 关 | Loop 设备支持（kmod-loop + losetup，约 20KB）。把镜像文件挂成块设备 |
| `with_webdav` | 关 | **WebDAV 共享**（lighttpd + webdav 模块，约 2MB）。把 U 盘挂成 `/dav/` |
| `with_mwan3` | 关 | **MWAN3 多线负载均衡 + 多拨**（syncdial/macvlan，约 300KB）。需有线 PPPoE 上游 |
| `with_maofan` | 关 | **MaoFan 猫点饭主题**（现代界面 + 家庭网络仪表盘，约 0.5MB） |
| `qos_engine` | `none` | 队列管理：`none` / `sqm`（CAKE，开箱即用）/ `qosmate`（可按 DSCP 分类） |
| `cc_engine` | 空 | TCP 拥塞控制算法，**逗号分隔可多选**：`bbr` / `hybla` / `scalable`。例 `bbr,hybla` |
| `source` | `fanchmwrt` | 源码来源：`fanchmwrt` / `immortalwrt` / `openwrt` / `xwrt` |

> **`workflow_dispatch` 的 inputs 上限是 25 个**（GitHub 硬限制）。
> 当前刚好 25 个；再加参数时必须先合并现有的，否则工作流会在启动阶段直接
> `startup_failure`（连 job 都不创建，看不到任何日志）。

### 自动联动规则

这些规则在参数解析阶段自动执行，无需手动处理：

```
with_ssrplus=true, with_xray=false   → 自动开启 with_xray（ssr-plus 需要内核）
with_ss_full=true, with_ssrplus=false → 自动关闭 with_ss_full（内核脱离界面无意义）
with_ss_full=true, device≠k2-32m      → 强制关闭（7MB 放不下）
with_ssrplus=true, device=k2-16m      → 强制关闭 with_ssrplus 和 with_xray（见空间限制）
with_ttyd/wol/wifischedule/advreboot/upnp/filebrowser=true, device=k2-8m
                                       → 强制关闭（可写区仅 320KB）
with_usb=true, device=k2-8m          → 强制关闭（仅 k2-16m 与 k2-32m 的 DTS 启用 ehci/ohci）
with_exfat/with_ntfs=true, with_usb≠true → 强制关闭（只对 U 盘有意义）
with_usb=false, device=k2-8m         → 强制关闭（8M 放不下 USB 包）
qos_engine≠none, cc_engine 含 bbr     → ::error 退出（root qdisc 只能有一个）
```

### 各设备功能可用性

| 参数 | `k2-8m` | `k2-16m` | `k2-32m` |
|---|---|---|---|
| `use_cache` | ✅ | ✅ | ✅ |
| `use_ccache` | ✅ | ✅ | ✅ |
| `with_hnat` | ✅ | ✅ | ✅ |
| `keep_sfe` | ✅ | ✅ | ✅ |
| `with_xray` | ❌ 强制关闭 | ⚠️ 可用（余约 1.2MB） | ✅ 可用 |
| `with_ttyd` | ❌ 强制关闭 | ✅ 可用（470KB） | ✅ 可用 |
| `with_wol` | ❌ 强制关闭 | ✅ 可用（18KB） | ✅ 可用 |
| `with_wifischedule` | ❌ 强制关闭 | ✅ 可用（6KB） | ✅ 可用 |
| `with_advreboot` | ❌ 强制关闭 | ✅ 可用（13KB） | ✅ 可用 |
| `with_upnp` | ❌ 强制关闭 | ⚠️ 可用（160KB） | ✅ 可用 |
| `with_filebrowser` | ❌ 强制关闭 | ✅ 可用（1KB） | ✅ 可用 |
| `with_ftp` | ❌ 强制关闭 | ⚠️ 可用（145KB） | ✅ 可用 |
| `with_usb` | ❌ 强制关闭 | ✅ 可用（需改装硬件） | ✅ 可用（需改装硬件） |
| `with_exfat` | ❌（随 with_usb 关闭） | ✅ 可用 | ✅ 可用 |
| `with_ntfs` | ❌（随 with_usb 关闭） | ✅ 可用 | ✅ 可用 |
| `with_loop` | ❌ 强制关闭 | ✅ | ✅ |
| `with_webdav` | ❌ 强制关闭（约 2MB） | ✅ | ✅ |
| `with_mwan3` | ❌ 强制关闭（约 300KB） | ✅ | ✅ |
| `with_maofan` | ❌ 强制关闭（约 0.5MB） | ✅ | ✅ |
| `qos_engine` | ❌ 强制关闭 | ✅ | ✅ |
| `cc_engine` | ❌ 强制关闭 | ✅ | ✅ |
| `with_ssrplus` | ❌ 强制关闭 | ❌ 强制关闭（超 4.8MB） | ✅ 可用 |
| `with_ss_full` | ❌ 强制关闭 | ❌ 强制关闭 | ✅ 可用 |

图例：✅ 可用　⚠️ 可用但余量紧张　❌ 会被自动关闭

> **注意**：`with_loop` / `with_webdav` / `with_mwan3` / `with_maofan` /
> `qos_engine` / `cc_engine` 这 6 个已写入 8M 的强制关闭列表，在 `k2-8m`
> 上勾选会在预算阶段被关掉并输出 `::warning`。8M 可写区只有 320KB，这组
> 参数任何一项都放不下（最小的是 loop 约 20KB）。
>
> **16M 上这些新参数的体积是估算值**（尚未实测）：loop 20KB、webdav 约 2MB、
> mwan3 约 300KB、maofan 约 0.5MB、sqm 约 1MB、qosmate 约 1.5MB、cc 约 60KB。
> 如果 16M 上报余量偏负，优先怀疑这批估值偏乐观。

**`k2-16m` 上的降级顺序**（超限时按体积从大到小依次放弃）：

```
① 关 with_ssrplus（含 xray，直接双关）
② 关 with_xray（3.5MB）
③ 关 qos_engine=qosmate（1.5MB）
④ 关 with_webdav（2MB）
⑤ 关 qos_engine=sqm（1MB）
⑥ 关 with_ttyd（470KB）
⑦ 关 with_maofan（0.5MB）
⑧ 关 with_mwan3（300KB）
⑨ 关 with_upnp（160KB）
⑩ 关 cc_engine（60KB）
⑪ 关 with_loop（20KB）
```

每次降级都会在日志里输出 `::warning`，说明关了哪项、原本会超多少。
勾了 `with_ssrplus` 则直接关闭 xray 和 ssr-plus 两项（见上文）。

### 各设备推荐配置

| 用途 | `k2-8m` | `k2-16m` | `k2-32m` |
|---|---|---|---|
| 纯路由（最快） | 默认即可 | 默认即可 | 默认即可 |
| 加 Web 终端 | — | + `with_ttyd` | + `with_ttyd` |
| 加常用工具 | — | + `with_ttyd` + `with_wol` + `with_advreboot` | 同左 |
| 跑 trojan | — | + `with_xray`（keep_sfe 保持默认关闭） | + `with_xray` + `with_ssrplus` |
| 全功能 | — | 放不下 | 全部勾选约 27.9MB（分区 31.7MB，余 3.75MB）<br>再加上 webdav(2MB)/maofan(0.5MB)/mwan3(0.3MB) 需自行确认余量 |

## 空间限制（实测数据）

| 设备 | firmware 分区 | 空固件镜像 | 剩余可写区 |
|---|---|---|---|
| `k2-8m` | 7.87 MB | 7.34 MB | **约 0.32 MB** |
| `k2-16m` | 15.69 MB | 10.94 MB | **约 4.75 MB** |
| `k2-32m` | 31.69 MB | 10.94 MB | **约 20.75 MB** |

### 各功能的空间开销（实测）

| 组合 | 镜像增量 | 总镜像 | 16M 可行 |
|---|---|---|---|
| 基础固件 | — | 10.94 MB | ✅ 余 4.75MB |
| + `with_xray` | 约 3.5 MB | 约 14.4 MB | ✅ 余约 1.2MB |
| + `with_ssrplus` | 再 +5.9 MB | **20.3 MB** | ❌ **超 4.8MB** |
| + `with_ss_full` | 再 +7 MB | 约 27 MB | ❌ 仅 32M |

**关键结论**：

- `with_ssrplus` **只能在 `k2-32m` 上使用**。16M 上编出来的镜像超限，
  `make` 会丢弃 `squashfs-sysupgrade.bin`，产物里只剩 `initramfs-kernel.bin`
  —— 那个不能刷进 flash。
- 在 `k2-16m` 上勾选 `with_ssrplus` 会**自动关闭 xray 和 ssr-plus 两项**，
  编出的是基础固件，不会给你不可刷的残包。
- 想用图形代理界面，只能换 32MB 芯片。

## 加速功能说明

固件里有两套 offload 机制，都容易和代理冲突：

| 模块 | 名称 | 机制 | 与代理冲突 |
|---|---|---|---|
| `kmod-shortcut-fe` | **SFE** | 独立快捷通道，绕过 netfilter | **会冲突** |
| `kmod-nf-flow` + `kmod-nft-offload` | flowtable | nftables 原生 flow 表 | **同样会冲突** |

**这两条路径都会绕过 netfilter 的转发链**，TPROXY 建立的重定向收不到后续数据包，
表现为"能连上但卡住"或"部分站点打不开"。区别只是 SFE 更激进。

因此 `keep_sfe` 的取舍：

| 场景 | keep_sfe | flowtable |
|---|---|---|
| 跑代理（默认） | **false** | **必须关闭** |
| 纯路由，要满速 | true（需接受代理不工作） | 可开 |

**关于 fastnat 面板的"排除代理流量"**

面板上没有这个功能，也没有办法实现：SFE 模块（`shortcut-fe-cm.ko`）的排除条件
全部是内核内部状态判定（广播/组播、无 conntrack、ALG、TCP 未建立、LOCAL_OUT、
FWX_APPID 等），没有暴露任何按端口、mark 或接口筛选的用户可配开关。
sysfs 只提供 `/sys/sfe_cm/enabled` 一个总开关。

所以"两者都要"做不到。要跑代理就必须关掉 offload，没有折中方案。

关闭方法：

```sh
# SFE
uci set fastnat.global.enabled='0'
uci commit fastnat
/etc/init.d/fastnat stop

# flowtable（若曾开启）
uci set firewall.@defaults[0].flow_offloading='0'
uci commit firewall
/etc/init.d/firewall restart
```

**性能影响对 K2 可忽略**：MT7620A 关掉 offload 后 CPU 转发仍有 300–400Mbps，
高于百兆网口上限，也高于这台机器无线中继的实际带宽。

### 关于 MT7620A 的"HWNAT"

**这颗 SoC 没有 PPE 硬件加速单元**。fastnat 面板里那些"硬件加速"选项在 K2
上不会产生硬件效果，实际起作用的是软件实现的 SFE 和 flowtable。

真正的 HWNAT 出现在 MT7621 / MT7622 / MT7981 等芯片上。

## 目录结构

```
.github/workflows/build.yml          编译工作流
.github/workflows/clear-cache.yml    清理编译缓存（按设备/类型筛选）
.github/workflows/cleanup.yml        综合清理（缓存/产物/运行记录，含定时任务）

config/k2-8m.config                  8MB flash 编译配置
config/k2-16m.config                 16MB flash 编译配置
config/k2-32m.config                 32MB flash 编译配置

patches/mt7620a_phicomm_k2-16m.dts   16M 分区表设备树
patches/mt7620a_phicomm_k2-32m.dts   32M 分区表设备树

patches/conditional/                 **只在对应开关勾选时才注入的文件**
  30-webdav.conf                     lighttpd WebDAV 配置（with_webdav）
  99-webdav-init                     WebDAV 首启初始化：生成随机密码/修权限
  99-maofan-default-theme            MaoFan 预置为默认主题（with_maofan）
  tcp-fq                             fq 调度器开机脚本（with_bbr）
  qosmate-inline-rules.nft           qosmate 的 DSCP 分类规则
                                     （用户提供的 24 条，经 nft --check 验证）

files/                               无条件覆盖层（随每次构建进 rootfs）：
  etc/config/fstab                   U 盘自动挂载策略（不写死 UUID）
  etc/rc.local                       开机自启：fwx 初始化、SSR 依赖占位、
                                     特征库图标自愈
  etc/crontabs/root                  定时任务（特征库巡检 + SSR 订阅更新）
  usr/bin/*.sh                       各类兜底与自愈脚本（见下）

scripts/register_device.py           注册 16M/32M 设备到 mt7620.mk（幂等）
scripts/configure_ssrplus.py         ssr-plus 开关、helloworld feed、SFE 取舍
scripts/configure_ss_full.py         SS/SSR 内核（必须在 ssrplus 之后执行）
scripts/configure_fastnat.py         fastnat 面板（只控界面，不碰内核模块）
scripts/configure_tools.py           可选组件逐项开关（ttyd/wol/wifischedule/
                                     advreboot/upnp/filebrowser/ftp/loop/
                                     mwan3/webdav/maofan/qosmate/sqm/bbr…）
scripts/configure_usb.py             USB 2.0 支持（仅改装机）
scripts/strip_fwx.py                 非 fanchmwrt 源码时为固件剥离厂商专属组件
                                     （fwx 全家桶 / luci-theme-fanchmwrt）
scripts/fix_rust_llvm.py             关闭 rust 宿主编译的 LLVM 下载（该 CDN 已 404）

scripts/test_cache_filter.sh         缓存清理过滤逻辑自测
scripts/test_cache_switches.sh       缓存开关逻辑自测
scripts/test_xray_switch.sh          xray 开关逻辑自测
```

## 自定义内容说明

上游源码不含 K2 的大容量变体，本仓库通过以下改动实现：

1. **DTS**：firmware 分区扩展
   - 16M：`0x50000 0x7b0000` → `0x50000 0xfb0000`
   - 32M：`0x50000 0x7b0000` → `0x50000 0x1fb0000`
2. **设备定义**：`register_device.py` 在 `mt7620.mk` 插入
   `Device/phicomm_k2-16m`（IMAGE_SIZE 16064k）和
   `Device/phicomm_k2-32m`（IMAGE_SIZE 32448k）
3. **第三方 feed**：启用 ssr-plus 时追加 `fw876/helloworld`，
   并强制关闭其中 23 个不需要的包（mihomo、hysteria、naiveproxy、
   shadowsocks-rust、mosdns、chinadns-ng 等），否则镜像会超限数 MB

脚本全部带幂等保护，重复执行不会产生重复条目。

## 缓存机制

两类缓存，通过 `actions/cache` 持久化：

| 缓存 | 路径 | 内容 | 收益 |
|---|---|---|---|
| `dl-*` | `openwrt/dl` | 软件包源码压缩包（约 550MB） | 省约 20 分钟 |
| `ccache-*` | `openwrt/.ccache` | 编译中间产物（约 400MB） | 省约 35 分钟 |

**ccache 需要 `CONFIG_DEVEL=y`**。OpenWrt 的 `config CCACHE` 声明是
`bool "Use ccache" if DEVEL`，不开 DEVEL 时该符号不存在，`make defconfig`
会静默丢弃 `CONFIG_CCACHE=y`，导致 ccache 完全不生效、目录始终为空。
workflow 已自动处理这一点。

缓存 key 格式为 `<type>-<device>-<配置哈希>`，配置变更会重建，但
`restore-keys` 会回退匹配同设备的旧缓存。GitHub 缓存 7 天不访问会自动清除。

### 清理

| 工作流 | 用途 |
|---|---|
| **清理编译缓存** | 按设备/类型精细筛选，`仅预览` 默认开启 |
| **清理（缓存/产物/运行记录）** | 综合清理，支持 `keep_days`，每月 1 号自动跑一次 |

## 编译耗时参考

| 场景 | 耗时 |
|---|---|
| 冷启动（无缓存） | 约 85 分钟 |
| 有 dl + ccache 缓存 | 约 50 分钟 |
| 仅基础固件（含缓存） | 约 45 分钟 |
| 首次编 SS/SSR（构建 Rust 工具链） | 额外 +50 分钟 |

## 硬件改装说明

### 更换 Flash（8MB → 32MB）

**必须改源码**，否则内核认不到新容量：

| 改动 | 位置 |
|---|---|
| 分区表 | `patches/mt7620a_phicomm_k2-32m.dts`，firmware 分区扩到 `0x1fb0000` |
| 镜像上限 | `register_device.py`，`IMAGE_SIZE := 32448k` |

**推荐芯片**：`MX25L25645GM2I-10G`（Macronix，32MB，200mil 8-SOP）
—— 和原装 GD25Q64C 同为 8-SOP 208mil，可直接焊。
官方参数表确认该型号同时提供 200mil 8-SOP 和 300mil 16-SOP 两种封装，
买 M2I 后缀的是 8 脚。

### 更换内存（64MB → 256MB）

**不需要改源码**。内存容量由 U-Boot 上电探测后传给内核，内核不硬编码。

MT7620A 支持上限 256MB DDR2（16 位位宽）。

注意事项：

- 内存是 **84-ball FBGA** 封装，焊盘在芯片底部，需热风枪 + 助焊膏，
  焊接难度远高于 Flash 的 SOP-8
- 原厂 U-Boot 可能写死 64MB 参数，换 Breed 更稳妥
- 换完进系统用 `free -m` 确认，应显示约 24xxxx KB

### USB 2.0

**需要改源码 + 硬件焊接**：

| 部分 | 处理 |
|---|---|
| 硬件 | 焊 USB 母座，D+/D- 接 MT7620A 的 USB 引脚，接 5V |
| 设备树 | `mt7620a.dtsi` 里 `&ehci` / `&ohci` 默认 `status = "disabled"`，k2-32m 的 DTS 已加 `status = "okay"` |
| 内核包 | `with_usb` 开关，带入 kmod-usb2/ohci/storage + ext4/vfat |

**k2-16m 与 k2-32m 的 DTS 都启用了 USB**，两者都可勾 `with_usb`；k2-8m 可写区仅 320KB，会被强制关闭。

## 刷机注意

- **换芯片前必须先备份原 8MB 芯片全文**，`factory` 分区含 WiFi
  射频校准数据和 MAC 地址，丢失后无线不可用
- 8MB 原机建议先用 `k2-8m` 版验证，确认配置能持久化
- 刷写前在 Breed 里备份当前固件，出问题可回退
- 16M/32M 版刷入前确认分区表已正确（`cat /proc/mtd` 看 firmware 大小）

## 软件包管理（apk）

**OpenWrt 25.12 起官方源只发布 apk 格式**（`packages.adb` + `index.json`），
不再提供 `.ipk` 和 `Packages.gz`。本固件因此使用 `apk` 而非 `opkg`。

实测分界线：

| 版本 | `Packages.gz`（opkg） | `packages.adb`（apk） |
|---|---|---|
| 23.05.5 / 24.10.8 | ✅ 200 | ❌ 404 |
| 25.12.0 / 25.12.6 | ❌ 404 | ✅ 200 |

### 命令对照

| 用途 | opkg | apk |
|---|---|---|
| 更新索引 | `opkg update` | `apk update` |
| 安装 | `opkg install 包名` | `apk add 包名` |
| 删除 | `opkg remove 包名` | `apk del 包名` |
| 已装列表 | `opkg list-installed` | `apk list --installed` |
| 搜索 | `opkg list \| grep 关键词` | `apk search 关键词` |
| 查看信息 | `opkg info 包名` | `apk info 包名` |
| 升级全部 | `opkg upgrade` | `apk upgrade` |
| 清理缓存 | `rm -rf /var/opkg-lists` | `apk cache clean` |

### 常用示例

```sh
apk update                      # 拉取索引（首次必做）
apk add htop tcpdump            # 装多个
apk add --no-cache curl         # 不保留缓存，省空间
apk info -L 包名                # 查看包内文件列表
apk del --purge 包名            # 连配置一起删
```

### 手动安装本地包

```sh
apk add --allow-untrusted /tmp/xxx.apk
```

`.apk` 是 tar.gz 格式，也可以用 `tar tzf xxx.apk` 看内容。

### 为什么不能沿用 opkg

即使固件里还留着 `opkg`，也装不了任何东西：源上没有 `Packages.gz`，
`opkg update` 全部 404，`/var/opkg-lists/` 永远是空的。
此时 `opkg install` 连本地 `.ipk` 都会报
`incompatible with the architectures configured` ——
因为索引为空时它无法确认 `mipsel_24kc` 是合法架构。

另外，固件的 `/usr/lib/opkg/status` 只有 `Conffiles:` 段、没有任何
`Package:` 记录，这是 OpenWrt 的正常行为：**编译进镜像的包不写入 opkg 数据库**，
只有事后用 opkg 装的才写。所以全新刷机后 `opkg list-installed` 为空不是故障。

## FTP 文件共享（with_ftp）

勾选 `with_ftp` 后固件自带 vsftpd，用于在局域网内读写 U 盘或存储。

### 首次配置

固件只装软件，账号和防火墙要自己配：

```sh
# 1. 建账号，家目录指向要共享的目录
mkdir -p /mnt/sda1 && chmod 777 /mnt/sda1
echo 'ftpuser:x:1000:1000:ftpuser:/mnt/sda1:/bin/false' >> /etc/passwd
echo 'ftpuser:x:1000:' >> /etc/group
passwd ftpuser

# 2. 放行端口（21 控制 + 50000-50100 被动模式）
uci add firewall rule
uci set firewall.@rule[-1].name='Allow-FTP'
uci set firewall.@rule[-1].src='lan'
uci set firewall.@rule[-1].proto='tcp'
uci set firewall.@rule[-1].dest_port='21 50000-50100'
uci set firewall.@rule[-1].target='ACCEPT'
uci commit firewall && /etc/init.d/firewall reload

# 3. 启动并设为开机自启
/etc/init.d/vsftpd enable
/etc/init.d/vsftpd start
```

### U 盘中文文件名

vfat 默认按 iso8859-1 挂载，中文会乱码。给挂载点加 UTF-8 选项：

```sh
uci set fstab.@mount[0].options='iocharset=utf8,utf8=1,umask=0000'
uci commit fstab
umount /mnt/sda1 && mount /dev/sda1 /mnt/sda1 -o iocharset=utf8,utf8=1,umask=0000
```

### 已知问题

**不要加 `utf8_filesystem=YES`**。该参数在 24.10 版 vsftpd 配 25.12 内核时，
会让进程以 `exit=2` 静默退出且不打任何日志。中文文件名改用上面的
vfat `iocharset=utf8` 解决，与 vsftpd 无关。

**`allow_writeable_chroot=YES` 是必须的**。少了它，家目录可写时登录会被拒。

**`secure_chroot_dir=/var/run/vsftpd` 目录必须存在**，否则 vsftpd 启动即退出。

## WebDAV 共享（with_webdav）

固件自带 lighttpd + mod_webdav，把 `/mnt/sda1`（U 盘）挂成 WebDAV。

| 项 | 值 |
|---|---|
| 地址 | `http://<路由器IP>:8080/dav/` |
| 端口 | **8080**（避开 uhttpd 的 80） |
| 账号 | 首次开机**随机生成**，见 `/root/webdav-credentials.txt` |
| 开机自启 | 有（`S50lighttpd`） |

编译时注入三样东西：

1. `30-webdav.conf` → `/etc/lighttpd/conf.d/`
2. `99-webdav-init` → `/etc/uci-defaults/`（建账号、修权限、建目录）
3. `/etc/rc.d/S50lighttpd` 软链接

### 两个必踩的坑

**认证文件权限**：lighttpd 以 `http` 用户运行。`webdav.user` 若是
`600 root:root` 会读不到，日志报 `fdevents_load_file(): Permission denied`，
HTTP 一直 401（即使密码正确）。必须：

```sh
chgrp www-data /etc/lighttpd/webdav.user
chmod 640 /etc/lighttpd/webdav.user
```

**挂载点兜底**：U 盘没插时 `/mnt/sda1` 不存在，lighttpd 会报 500。
初始化脚本先 `mkdir -p /mnt/sda1`，至少返回 404 而不是内部错误。

## MaoFan 主题（with_maofan）

现代极简 UI + 家庭网络仪表盘，四个包：

| 包 | 说明 |
|---|---|
| `maofan-data` | ucode 后台采集器 |
| `maofan-stun` | 纯 C 的 NAT 探测工具 |
| `luci-theme-maofan` | 主题 |
| `luci-app-maofan` | 仪表盘 |

从 `huladabang/luci-theme-maofan` 取源码，注入 `package/maofan/`。

**默认主题**：自带的 `uci-defaults/30-luci-theme-maofan` 只**注册**主题
不激活（作者有意保留用户当前选择）。本仓库额外注入
`99-maofan-default-theme`，勾上 `with_maofan` 刷完机就是 MaoFan 主题。

**仪表盘的「硬件加速」是误报**：它看到 `nf_flow_table` 存在就标绿，
但 MT7620A 没有 PPE 引擎，实际是软件 flowtable（见「加速功能说明」）。

## 队列管理（qos_engine）与拥塞控制（cc_engine）

两个**独立维度**，容易混：

| 参数 | 管什么 | 取值 |
|---|---|---|
| `qos_engine` | **队列调度**（root qdisc） | `none` / `sqm` / `qosmate` |
| `cc_engine` | **TCP 拥塞控制**（sysctl） | 逗号多选：`bbr` `hybla` `scalable` |

### qos_engine

| 取值 | 内容 |
|---|---|
| `sqm` | `sqm-scripts` + `luci-app-sqm` + CAKE，填个带宽就能用 |
| `qosmate` | `hudra0/qosmate`（nftables 分类）+ LuCI 前端 + 中文 lmo |

两者**互斥**（都接管 root qdisc），用 choice 从参数层面保证。

**qosmate 的依赖**（12 个 kmod + 前端）：`kmod-veth` `kmod-netem`
`kmod-sched-ctinfo` `kmod-sched-red` `tc-full` `ip-full` `jq`
`coreutils-sleep` `luci-lib-jsonc` `lua` `kmod-sched` `kmod-sched-cake`
`kmod-ifb` —— 缺一个就会被 `make defconfig` 整行丢弃（见「已知限制」）。

**qosmate 的汉化**：它的 Makefile 不用 `luci.mk`，`po/zh_Hans/` 不会被编译。
本仓库在构建时调 `po2lmo` 把 zh_Hans 编成
`/usr/lib/lua/luci/i18n/qosmate.zh-cn.lmo`。

### cc_engine

| 算法 | 大小 | 说明 |
|---|---|---|
| `bbr` | 60KB | 抗丢包，另需 `kmod-sched` |
| `hybla` | 30KB | 高延迟 / 卫星链路 |
| `scalable` | 30KB | 高带宽大窗口 |

**与 qos_engine 的冲突**：`bbr` 会额外挂 `root fq`（`tcp-fq` 脚本），
和 SQM/QoSmate 的 `cake`/`hfsc`/`htb` 抢同一个 root qdisc。所以
`qos_engine != none` 且 `cc_engine` 含 `bbr` 时会直接 `::error` 退出。

`hybla` / `scalable` 只改 sysctl（不动 qdisc），**可以和 SQM/QoSmate 共存**。

> 注：BBR 的 pacing 在 SQM 的 CAKE 下由 CAKE 提供，所以跑 SQM 时
> 把 `cc_engine` 留空或换成 hybla/scalable 就好。

## MWAN3 多线负载均衡 + 多拨（with_mwan3）

| 包 | 说明 |
|---|---|
| `mwan3` + `luci-app-mwan3` | 多线负载均衡 / 故障切换 |
| `luci-app-syncdial` | **多拨**：macvlan 造虚拟 WAN + 各自拨号 |
| `kmod-macvlan` | 多拨的虚拟网卡驱动 |
| `ipset` / `iptables` / … | mwan3 依赖 |

**前提**：需要**有线 PPPoE 上游**，并且运营商允许同一账号多拨。
无线中继（`phy0-sta0`）只有一个上游，多拨填了也没用。

## Loop 设备与 BBR 的 fq（with_loop / with_bbr）

- **`with_loop`**：`kmod-loop` + `losetup`，让普通文件也能挂成块设备。
  典型用途是在 exFAT 的 U 盘上放一个 ext4 镜像，当作安装目录（exFAT
  不支持符号链接和权限位，apk 装不进去）。
  注意 `CONFIG_BLK_DEV_LOOP` 在上游 config 里是 `not set`，
  且 busybox 的 losetup applet 默认也没开（`BUSYBOX_DEFAULT_LOSETUP=n`），
  所以两个都要补。

- **`with_bbr` 的 `tcp-fq`**：BBR 需要 fq 调度器做 pacing。脚本遍历
  `/sys/class/net/*`（跳过 `lo` / 网桥 / 虚拟设备）自动挂 fq，
  不写死接口名（无线中继下 WAN 是 `phy0-sta0`，有线下是 `eth0`/`pppoe-wan`）。

  > **脚本第一行必须是 `#!/bin/sh /etc/rc.common`**。写成 `#!/bin/sh`
  会导致只定义函数、没有任何入口调用，`/etc/init.d/tcp-fq start`
  静默无效果（个坑实际踩过）。

## 源码来源（source）

| 取值 | 仓库 @ 分支 |
|---|---|
| `fanchmwrt`（默认） | `fanchmwrt/fanchmwrt` @ `fanchmwrt-25.12.6` |
| `immortalwrt` | `immortalwrt/immortalwrt` @ `openwrt-25.12` |
| `openwrt` | `openwrt/openwrt` @ `v25.12.6` |
| `xwrt` | `x-wrt/x-wrt` @ `master` |

**2026-12 修复的两个构建问题**：

1. **rust 宿主编译器**：`feeds/packages/lang/rust/Makefile` 硬编码了
   `llvm.download-ci-llvm=true`，去 `ci-artifacts.rust-lang.org` 拉预编译
   LLVM；而 rust 1.96.0 那个构件 **404**，bootstrap 直接失败
   （`ERROR: failed to download llvm from ci`）。
   `fix_rust_llvm.py` 把它改成 `false`，改为源码本地构建。
2. **非 fanchmwrt 源码要剥离厂商组件**：config 里的 60+ 项 fwx 组件
   （`fwxd`、`luci-app-fwx-*`、`luci-theme-fanchmwrt` 等）**只存在于
   fanchmwrt 的专属 feed**，immortalwrt / openwrt / xwrt 没有。
   `strip_fwx.py` 在构建时静默剥离这些选项（不剥离会 `Cannot install
   package luci-app-fwx-*` 后 Error 255）。

## 已知限制

- 原厂 64MB 内存版本跑满 LuCI 后余量紧张；改装 256MB 版无此问题
- 8MB 版 JFFS2 需要至少 5 个 64KB 块（约 320KB）才能挂载，低于此值
  overlay 会退化到 `/tmp/root` 导致配置不保存
- 16MB 装不了 ssr-plus（超 4.8MB），已自动降级
- 换大容量芯片后如果仍用原厂 U-Boot，可能无法识别新容量，建议刷 Breed
- MT7620A 是**单核**，默认 580MHz（Breed 可超至 620MHz），RPS / SMP affinity 之类的多核调优无效
- MT7620A **无 PPE 硬件加速**，所谓 HNAT 在此平台是软件实现
- Kcptun / xkcptun 类 UDP 加速在单核 580MHz 上会严重拖慢路由，不建议使用
- `workflow_dispatch` 的 inputs 上限是 **25 个**（GitHub 硬限制，当前正好 25）。
  超了会在工作流启动阶段直接 `startup_failure`——连 job 都不创建，
  日志页什么都没有，只有提示
  `you may only define up to 25 inputs for a workflow_dispatch event`

### `make defconfig` 会静默丢掉依赖不满足的包

这是本仓库反复踩的坑，务必记住：

**依赖不可满足时，`make defconfig` 会把整个包从 config 里删除——不报错、
不告警，也不留 `# CONFIG_PACKAGE_xxx is not set` 那一行**（整行消失）。
最终 manifest 里就没有它，而构建看起来完全正常。

踩过的两次：

| 包 | 缺少的依赖 | 后果 |
|---|---|---|
| `lighttpd-mod-authn_file` | `lighttpd-mod-auth` | #79 缺包（已修） |
| `luci-app-store` | 未定位（iStore 最终移除） | #76~#78 三连败 |

`config.buildinfo` 里能看到：`CONFIG_PACKAGE_luci-app-store` **整行消失**，
不是 `is not set` —— 这就是「整个包被丢弃」的特征。

**排查方法**：勾选后看 `config.buildinfo` 里该包是否仍存在且为 `=y`；
只在 `manifest` 里查还不够（那时已经晚了）。

**对策**：在 `configure_tools.py` 里把依赖**逐个显式列全**（照抄上游
Makefile 的 `DEPENDS` / `LUCI_DEPENDS`），不要指望自动解析。

### 构建日志拿不到怎么办

本仓库的 Actions 日志接口一直返回 403（deploy key 无权限）。
所以失败诊断写在两处：

- **job summary** —— 在 Actions 页面（需浏览器）
- **`::error` annotation** —— 可通过 API 读：

  ```
  GET /repos/<owner>/<repo>/check-runs/<job_id>/annotations
  ```

  编译失败时会把关键错误行与末尾 20 行打进去。

## 许可证

[MIT](LICENSE)
