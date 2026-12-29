// The ear for "Hey Bolt". See ear.cpp.
#pragma once
#include <onnxruntime_c_api.h>

#include <cstdint>
#include <memory>
#include <string>
#include <vector>

/** How loud each of 80 pitches is in 25 ms of sound, the way Kaldi does it. */
class Pitches {
public:
    static constexpr int BINS = 80, RATE = 16000;
    Pitches();
    void read(const float* sound, float* out) const;

private:
    std::vector<float> window_, weights_;
    std::vector<int> first_, last_;
    std::vector<float> cos_, sin_;
};

class Ear {
public:
    /** library: the file name of onnxruntime. model: the bytes of bolt.onnx, only needed during this call. */
    Ear(const char* library, const void* model, size_t size);
    ~Ear();
    bool ready() const { return ready_; }
    const std::string& wrong() const;
    void again();
    std::vector<float> hear(const int16_t* sound, int count);

private:
    static constexpr int LOOK = 45, STEP = 32;  // it looks at 0.45 s of sound, and moves on by 0.32 s
    static constexpr int KEPT = 120;            // while it sleeps, it keeps the last 1.2 s: a word may begin softly
    bool is_quiet(const int16_t* sound, int count);
    void drop_old();
    struct Network;
    std::unique_ptr<Network> net_;
    Pitches to_pitches_;
    std::vector<float> sound_, pitches_;
    bool ready_ = false, asleep_ = false;
    float room_ = 1.f;  // how loud the room itself is
    int quiet_ = 0;     // how long it has been quiet, in samples
};
