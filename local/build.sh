#!/usr/bin/env bash
# 编译 examples/ 下的固件。Windows 上 make 无法处理含空格的路径，
# 这里用无空格别名路径 C:\esl0213c 作为编译器前缀绕过去。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TC_BIN="$ROOT/toolchain/tc32/tc32/bin"

[[ -x "$TC_BIN/tc32-elf-gcc" ]] || {
  echo "错误: 未找到 tc32 工具链，请先放到 toolchain/tc32/tc32/bin/" >&2
  exit 1
}

export PATH="$TC_BIN:$PATH"

if [[ "$ROOT" != *" "* ]]; then
  PREFIX="$TC_BIN/tc32"
elif [[ -d /c/esl0213c ]] && [[ "$(cd /c/esl0213c && pwd -P)" == "$(cd "$ROOT" && pwd -P)" ]]; then
  PREFIX="/c/esl0213c/toolchain/tc32/tc32/bin/tc32"
else
  cat >&2 <<EOF
错误: 当前路径含空格，make 会截断路径。
请先创建无空格别名（管理员不需要，普通权限即可）:

  powershell -Command "New-Item -ItemType Junction -Path C:\esl0213c -Target '$ROOT'"

然后重跑本脚本。
EOF
  exit 1
fi

TARGET="${1:-02_epd_bars}"
shift || true

if [[ "$TARGET" == "list" ]]; then
  ls -1 "$ROOT/examples" | grep -E '^[0-9]'
  exit 0
fi

echo "编译 examples/$TARGET  (tc32 前缀: $PREFIX)"
make -C "$ROOT/examples/$TARGET" TC32_PREFIX="$PREFIX" "$@"
echo
echo "产物: examples/$TARGET/build/"
ls -1 "$ROOT/examples/$TARGET/build/"*.bin 2>/dev/null || true
