#!/usr/bin/env bash
# Windows / Git Bash 适配层：包装上游 scripts/TLSR825xComFlasher.py
# 不改动上游文件，git pull 时不会冲突。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="$ROOT/.venv/Scripts/python.exe"
[[ -x "$PY" ]] || PY="$ROOT/.venv/bin/python3"
[[ -x "$PY" ]] || PY="$(command -v python3 || command -v python)"
FLASHER="$ROOT/scripts/TLSR825xComFlasher.py"
TACT=5000

die() { echo "错误: $*" >&2; exit 1; }

# 自动挑串口：优先 USB 转串口芯片，避开主板自带的 COM1
detect_port() {
  "$PY" - "$@" <<'PYEOF'
import sys
try:
    from serial.tools import list_ports
except ImportError:
    sys.exit(1)
USB = {'1A86', '0403', '10C4', '303A', '2341', '2A03', '1A86'}
ports = list(list_ports.comports())
usb = [p for p in ports if p.vid and ('%04X' % p.vid) in USB]
pick = (usb or ports)
print(pick[0].device if pick else '')
PYEOF
}

cmd_ports() {
  "$PY" - <<'PYEOF'
from serial.tools import list_ports
USB = {'1A86': 'CH340/CH343', '0403': 'FTDI', '10C4': 'CP210x', '303A': 'ESP32-S3', '2341': 'Arduino'}
rows = list(list_ports.comports())
if not rows:
    print('未发现任何串口。检查 USB 线是否插好、驱动是否安装。')
for p in rows:
    vid = '%04X' % p.vid if p.vid else '----'
    tag = USB.get(vid, '')
    mark = '  <== 可用' if tag else ''
    print('%-8s %s:%s  %-28s %s%s' % (p.device, vid, '%04X' % p.pid if p.pid else '----', p.description[:28], tag, mark))
PYEOF
}

cmd_backup() {
  local out="${1:-$ROOT/firmware/backup_$(date +%Y%m%d_%H%M%S).bin}"
  local port="${2:-$(detect_port)}"
  [[ -n "$port" ]] || die "没检测到串口，请手动指定，例如: $0 backup '' COM5"
  echo "备份 512KB Flash  $port -> $out"
  echo "看到 Activate 提示时确保价签已上电（RTS 接 3V3 可自动控电）"
  "$PY" "$FLASHER" -p "$port" -t "$TACT" rf 0 0x80000 "$out"
  echo "完成，备份大小: $(stat -c%s "$out" 2>/dev/null || echo '?') 字节"
}

cmd_flash() {
  local fw="${1:-}"; local port="${2:-$(detect_port)}"
  [[ -n "$fw" ]] || die "用法: $0 flash <固件.bin> [串口]"
  [[ -f "$fw" ]] || die "固件不存在: $fw"
  [[ -n "$port" ]] || die "没检测到串口，请手动指定，例如: $0 flash $fw COM5"
  echo "烧录 $fw -> $port (地址 0x0)"
  "$PY" "$FLASHER" -p "$port" -t "$TACT" -r wf 0 "$fw"
}

cmd_restore() {
  local bk="${1:-$ROOT/firmware/backup_orig.bin}"; local port="${2:-$(detect_port)}"
  [[ -f "$bk" ]] || die "备份文件不存在: $bk（先跑 $0 backup）"
  [[ -n "$port" ]] || die "没检测到串口，请手动指定"
  echo "还原 $bk -> $port (整片 512KB)"
  "$PY" "$FLASHER" -p "$port" -t "$TACT" -r wf 0 "$bk"
}

cmd_reset() {
  local port="${1:-$(detect_port)}"
  [[ -n "$port" ]] || die "没检测到串口，请手动指定"
  echo "擦除 ATC 配置区 0x79000..0x7ffff（保留 0x76000 的 MAC）"
  "$PY" "$FLASHER" -p "$port" -t "$TACT" -r es 0x79000 0x7000
}

cmd_probe() {
  local port="${1:-$(detect_port)}"
  [[ -n "$port" ]] || die "没检测到串口"
  echo "探测 $port（读 CPU PC 寄存器）..."
  "$PY" "$FLASHER" -p "$port" -t "$TACT"
}

case "${1:-help}" in
  ports)   cmd_ports ;;
  backup)  shift; cmd_backup "$@" ;;
  flash)   shift; cmd_flash "$@" ;;
  restore) shift; cmd_restore "$@" ;;
  reset)   shift; cmd_reset "$@" ;;
  probe)   shift; cmd_probe "$@" ;;
  help|*)
    cat <<'USAGE'
AESL0213C 烧录工具（Windows / Git Bash 适配层）

  ./local/esl.sh ports            列出串口，标出可用的 USB 转串口
  ./local/esl.sh probe [COMx]     探测连接（读 CPU PC 寄存器）
  ./local/esl.sh backup [out] [COMx]   备份整片 512KB 原厂固件
  ./local/esl.sh flash <bin> [COMx]    烧录固件到 0x0
  ./local/esl.sh restore [bak] [COMx]  还原原厂固件
  ./local/esl.sh reset [COMx]          只擦 ATC 配置区，保留 MAC

串口省略时自动检测。接线：TX-1kΩ-SWS，RX 并在电阻板侧，GND-GND，RTS-3V3。
常用固件：
  firmware/ble_epd.bin          主力：蓝牙刷图 + OTA
  firmware/epd_bars.bin         点屏自检（三色条纹）
  firmware/ble_uart_bridge.bin  BLE 串口透传
  firmware/findmy_tag_template.bin  FindMy 追踪牌模板
USAGE
    ;;
esac
