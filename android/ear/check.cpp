// Tries the ear on a computer: check  libonnxruntime.so  bolt.onnx  sound.raw (16 bit, 16000 a second)  answers.bin
#include "ear.h"
#include <cstdio>
#include <fstream>
#include <iterator>
#include <chrono>
int main(int n, char** a) {
    auto all = [](const char* f) { std::ifstream in(f, std::ios::binary); return std::vector<char>(std::istreambuf_iterator<char>(in), {}); };
    std::vector<char> model = all(a[2]), sound = all(a[3]);
    Ear ear(a[1], model.data(), model.size());
    if (!ear.ready()) { std::fprintf(stderr, "%s\n", ear.wrong().c_str()); return 1; }
    FILE* out = std::fopen(a[4], "wb"); auto t = std::chrono::steady_clock::now();
    const int16_t* s = reinterpret_cast<int16_t*>(sound.data()); size_t many = sound.size() / 2;
    for (size_t i = 0; i < many; i += 800) { auto got = ear.hear(s + i, std::min<size_t>(800, many - i)); std::fwrite(got.data(), 4, got.size(), out); }
    std::fclose(out); double took = std::chrono::duration<double>(std::chrono::steady_clock::now() - t).count(); std::printf("%.1f s of sound in %.2f s\n", many / 16000., took);
}
