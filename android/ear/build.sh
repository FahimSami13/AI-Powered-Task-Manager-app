#!/bin/bash
# Makes libbolt.so, the ear that waits for "Hey Bolt".
#   android/ear/build.sh  folder-of-the-NDK  headers-of-onnxruntime  [processor]  [where-to]
# The headers are in the folder "headers" of onnxruntime-android-1.28.0.aar (from Maven). NDK r28c was used.
set -e
here=$(cd "$(dirname "$0")" && pwd); kind=${3:-arm64-v8a}; out=${4:-$here/../libs/$kind}
case $kind in arm64-v8a) name=aarch64;; x86_64) name=x86_64;; esac
mkdir -p "$out"
"$1/toolchains/llvm/prebuilt/linux-x86_64/bin/$name-linux-android24-clang++" -std=c++17 -O2 -Wall -fPIC -shared -static-libstdc++ -fvisibility=hidden \
    -I"$2" "$here/ear.cpp" "$here/java.cpp" -o "$out/libbolt.so" -ldl -lm \
    -Wl,--exclude-libs,ALL -Wl,--gc-sections -Wl,-s -Wl,-z,max-page-size=16384 -Wl,-soname,libbolt.so
