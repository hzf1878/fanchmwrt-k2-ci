#!/bin/sh
# U 盘自动挂载兜底脚本
#
# 背景：/etc/config/fstab 的 anon_mount=1 让任意 U 盘插上后自动挂到
# /mnt/<卷标>，但 fstab 服务在开机早期运行，此时 USB 存储枚举可能
# 尚未完成，或者 exfat 模块还没加载，导致自动挂载失败。
# 这里在 rc.local 阶段再尝试一次，失败则重试。
#
# 不写死设备名和挂载点：不同机器上 U 盘可能是 /dev/sda、/dev/sdb，
# 分区也可能是 sda1 或 sda2，挂载点取决于卷标。这里统一探测。
#
# 不做任何破坏性操作：已经挂载的盘跳过，只在发现有未挂载的可挂分区时才动手。

set -u

TRIES=5
WAIT=4

log() { echo "$*"; logger -t usb-automount "$*" 2>/dev/null; }

# 列出所有已挂载的块设备
mounted_devs() {
    awk '$1 ~ /^\/dev\// { print $1 }' /proc/mounts 2>/dev/null
}

# 找出第一个尚未挂载、且有文件系统的 USB 分区
find_unmounted() {
    MOUNTED=$(mounted_devs)
    for part in /dev/sd[a-z][0-9]*; do
        [ -b "$part" ] || continue
        echo "$MOUNTED" | grep -qx "$part" && continue

        # 只处理 USB 存储：检查父设备的 uevent 里是否含 usb
        BASE=$(echo "$part" | sed 's/[0-9]*$//')
        SYS="/sys/class/block/$(basename "$BASE")"
        [ -r "$SYS/uevent" ] || continue
        grep -qi "PHYSDEVBUS=usb" "$SYS/uevent" 2>/dev/null || \
        grep -qi "usb" "$SYS/uevent" 2>/dev/null || continue

        # 必须有可识别的文件系统
        [ -n "$(blkid "$part" 2>/dev/null)" ] || continue

        echo "$part"
        return 0
    done
    return 1
}

# 探测并挂载
attempt() {
    PART=$(find_unmounted) || { log "无待挂载的 USB 分区"; return 1; }

    # 判断文件系统类型，选对应模块
    FSTYPE=$(blkid "$PART" 2>/dev/null | sed -n 's/.* TYPE="\([^"]*\)".*/\1/p')
    [ -z "$FSTYPE" ] && FSTYPE="auto"

    # 推导挂载点：优先用卷标，没有就用设备名
    LABEL=$(blkid "$PART" 2>/dev/null | sed -n 's/.* LABEL="\([^"]*\)".*/\1/p')
    [ -z "$LABEL" ] && LABEL=$(basename "$PART")
    MP="/mnt/$LABEL"

    mkdir -p "$MP"

    case "$FSTYPE" in
        exfat)  OPTS="rw,iocharset=utf8,fmask=0000,dmask=0000" ;;
        ntfs|ntfs3) OPTS="rw,iocharset=utf8,fmask=0000,dmask=0000" ;;
        vfat)   OPTS="rw,iocharset=utf8,umask=0000" ;;
        ext4|ext3|ext2) OPTS="rw" ;;
        *)      OPTS="rw" ;;
    esac

    if mount -t "$FSTYPE" -o "$OPTS" "$PART" "$MP" 2>/dev/null; then
        log "已挂载 $PART -> $MP ($FSTYPE)"
        return 0
    fi
    log "挂载 $PART 到 $MP 失败"
    return 1
}

# 重试循环
i=0
while [ "$i" -lt "$TRIES" ]; do
    if attempt; then
        exit 0
    fi
    # 已经全都挂上了，无需重试
    if ! find_unmounted >/dev/null 2>&1; then
        exit 0
    fi
    i=$((i + 1))
    [ "$i" -lt "$TRIES" ] && sleep "$WAIT"
done

log "重试 $TRIES 次后仍未挂载成功"
exit 0
