#!/bin/zsh
# 只对传入的独立试用版组装原生入口。资源目录必须事先放好。
set -euo pipefail
cd "${0:A:h}/.."
app=${1:?请指定已准备运行目录的衣映第四版.app绝对路径}
dir="$app/Contents"
for f in "$dir/Resources/product/launcher.py" "$dir/Resources/runtime/bin/python3.11" "$dir/Resources/bin/ffmpeg" "$dir/Resources/bin/ffprobe"
do
 [[ -f "$f" ]] || { print "缺少组件 $f"; exit 1; }
done
mkdir -p "$dir/MacOS"
cp tools/Info.plist "$dir/Info.plist"
cp tools/Yiying.icns "$dir/Resources/Yiying.icns"
swiftc -target arm64-apple-macos13 -O tools/Launcher.swift -o "$dir/MacOS/Yiying"
codesign --force --sign - "$app"
codesign --verify --strict --deep "$app"

