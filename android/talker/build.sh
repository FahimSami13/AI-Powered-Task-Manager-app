#!/bin/bash
# Makes libtalker.so and libtalkerfast.so, the bridge between the app and llama.cpp.
#   android/talker/build.sh  folder-of-the-NDK  folder-of-llama.cpp      (NDK r28c and llama.cpp b13792 were used)
set -e
ndk=$(realpath "$1"); llama=$(realpath "$2"); here=$(cd "$(dirname "$0")" && pwd); out=$here/../libs/arm64-v8a
clang=$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin/aarch64-linux-android24-clang++

make() {  # name, kind of processor
    work=$(mktemp -d)
    cmake -G Ninja -S "$llama" -B "$work" -DCMAKE_TOOLCHAIN_FILE="$ndk/build/cmake/android.toolchain.cmake" -DANDROID_ABI=arm64-v8a \
        -DANDROID_PLATFORM=android-24 -DANDROID_STL=c++_static -DCMAKE_BUILD_TYPE=Release -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
        -DBUILD_SHARED_LIBS=OFF -DLLAMA_BUILD_{TESTS,EXAMPLES,TOOLS,SERVER,APP,UI,COMMON}=OFF -DLLAMA_OPENSSL=OFF \
        -DGGML_OPENMP=OFF -DGGML_NATIVE=OFF -DGGML_CPU_ARM_ARCH="$2"
    ninja -C "$work" src/libllama.a ggml/src/libggml.a vendor/hash/libvendor-hash.a
    "$clang" -std=c++17 -O2 -fPIC -shared -static-libstdc++ -fvisibility=hidden -I"$llama/include" -I"$llama/ggml/include" \
        "$here/talker.cpp" -o "$out/$1" -Wl,--whole-archive "$work/src/libllama.a" -Wl,--no-whole-archive \
        "$work"/ggml/src/libggml{,-cpu,-base}.a "$work/vendor/hash/libvendor-hash.a" -llog -lm -ldl \
        -Wl,--exclude-libs,ALL -Wl,--gc-sections -Wl,-s -Wl,-z,max-page-size=16384 -Wl,-soname,"$1"
    rm -r "$work"
}

make libtalkerfast.so armv8.2-a+dotprod+fp16  # phones from about 2018 on
make libtalker.so armv8-a                     # older ones
