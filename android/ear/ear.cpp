// The ear for "Hey Bolt": it listens to sound all day and says how sure it is that somebody has just called.
//
// The sound becomes 80 numbers for every 10 ms (how loud each pitch is, on a logarithmic scale, the way the
// recogniser "zipformer" was trained on), and a small network (res/raw/bolt.onnx) turns 0.32 s of that at a time into
// one number per 40 ms. onnxruntime runs the network. The app has it anyway, for its other ears.
//
// Java side: Ear.java. The same code is checked on a computer against Python: see check.cpp in this folder.
#include "ear.h"

#include <dlfcn.h>

#include <algorithm>
#include <cmath>
#include <cstring>

namespace {
constexpr double PI = 3.14159265358979323846;
constexpr int WINDOW = 400, SHIFT = 160, FFT = 512, LOW = 20, HIGH = 7600;

double mel(double hz) { return 1127.0 * std::log(1.0 + hz / 700.0); }
}  // namespace

// ------------------------------------------------ sound to numbers

Pitches::Pitches() : window_(WINDOW), weights_(BINS * (FFT / 2)), first_(BINS), last_(BINS), cos_(FFT / 2), sin_(FFT / 2) {
    for (int i = 0; i < WINDOW; i++) {
        window_[i] = static_cast<float>(std::pow(0.5 - 0.5 * std::cos(2 * PI * i / (WINDOW - 1)), 0.85));
    }
    const double low = mel(LOW), step = (mel(HIGH) - low) / (BINS + 1);
    for (int b = 0; b < BINS; b++) {
        const double left = low + b * step, middle = left + step, right = middle + step;
        first_[b] = FFT / 2;
        for (int i = 0; i < FFT / 2; i++) {
            const double at = mel(static_cast<double>(RATE) / FFT * i);
            if (at > left && at < right) {
                weights_[b * (FFT / 2) + i] = static_cast<float>(at <= middle ? (at - left) / step : (right - at) / step);
                first_[b] = std::min(first_[b], i);
                last_[b] = i + 1;
            }
        }
    }
    for (int i = 0; i < FFT / 2; i++) {
        cos_[i] = static_cast<float>(std::cos(2 * PI * i / FFT));
        sin_[i] = static_cast<float>(-std::sin(2 * PI * i / FFT));
    }
}

/** sound: WINDOW values, -1 to 1. out: BINS values. */
void Pitches::read(const float* sound, float* out) const {
    float re[FFT] = {0}, im[FFT] = {0};
    double sum = 0;
    for (int i = 0; i < WINDOW; i++) {
        sum += sound[i];
    }
    const float middle = static_cast<float>(sum / WINDOW);
    for (int i = WINDOW - 1; i > 0; i--) {
        re[i] = ((sound[i] - middle) - 0.97f * (sound[i - 1] - middle)) * window_[i];
    }
    re[0] = (sound[0] - middle) * 0.03f * window_[0];

    for (int i = 1, j = 0; i < FFT; i++) {  // the usual fast Fourier transform
        int bit = FFT >> 1;
        for (; j & bit; bit >>= 1) {
            j ^= bit;
        }
        j ^= bit;
        if (i < j) {
            std::swap(re[i], re[j]);
        }
    }
    for (int size = 2; size <= FFT; size <<= 1) {
        const int half = size / 2, jump = FFT / size;
        for (int start = 0; start < FFT; start += size) {
            for (int k = 0; k < half; k++) {
                const float c = cos_[k * jump], s = sin_[k * jump];
                const int a = start + k, b = a + half;
                const float x = re[b] * c - im[b] * s, y = re[b] * s + im[b] * c;
                re[b] = re[a] - x, im[b] = im[a] - y;
                re[a] += x, im[a] += y;
            }
        }
    }
    float power[FFT / 2];
    for (int i = 0; i < FFT / 2; i++) {
        power[i] = re[i] * re[i] + im[i] * im[i];
    }
    for (int b = 0; b < BINS; b++) {
        float loud = 0;
        for (int i = first_[b]; i < last_[b]; i++) {
            loud += weights_[b * (FFT / 2) + i] * power[i];
        }
        out[b] = std::log(std::max(loud, 1.1920928955078125e-07f));
    }
}

// ------------------------------------------------ the network

struct Ear::Network {
    const OrtApi* api = nullptr;
    OrtEnv* env = nullptr;
    OrtSession* session = nullptr;
    OrtMemoryInfo* memory = nullptr;
    std::vector<std::string> in, out;
    std::vector<const char*> in_names, out_names;
    std::vector<OrtValue*> state;  // what it remembers: input i + 1 is output i + 1 of the time before
    std::string wrong;

    /** The names of what goes in or comes out. */
    bool names(bool of_in, std::vector<std::string>& into, std::vector<const char*>& pointers) {
        OrtAllocator* own;
        size_t many = 0;
        if (!good(api->GetAllocatorWithDefaultOptions(&own)) || !good(of_in ? api->SessionGetInputCount(session, &many) : api->SessionGetOutputCount(session, &many))) {
            return false;
        }
        for (size_t i = 0; i < many; i++) {
            char* name;
            if (!good(of_in ? api->SessionGetInputName(session, i, own, &name) : api->SessionGetOutputName(session, i, own, &name))) {
                return false;
            }
            into.push_back(name);
            own->Free(own, name);
        }
        for (const std::string& n : into) {
            pointers.push_back(n.c_str());
        }
        return true;
    }

    bool good(OrtStatus* status) {
        if (status == nullptr) {
            return true;
        }
        wrong = api->GetErrorMessage(status);
        api->ReleaseStatus(status);
        return false;
    }

    void forget() {
        for (OrtValue* v : state) {
            api->ReleaseValue(v);
        }
        state.clear();
    }

    bool empty() {  // everything it remembers is zero at the start
        forget();
        OrtAllocator* own;
        if (!good(api->GetAllocatorWithDefaultOptions(&own))) {
            return false;
        }
        for (size_t i = 1; i < in.size(); i++) {
            OrtTypeInfo* type;
            if (!good(api->SessionGetInputTypeInfo(session, i, &type))) {
                return false;
            }
            const OrtTensorTypeAndShapeInfo* shape;
            ONNXTensorElementDataType kind;
            size_t dims = 0;
            std::vector<int64_t> size;
            bool known = good(api->CastTypeInfoToTensorInfo(type, &shape)) && good(api->GetTensorElementType(shape, &kind)) && good(api->GetDimensionsCount(shape, &dims));
            size.resize(dims);
            known = known && good(api->GetDimensions(shape, size.data(), dims));
            api->ReleaseTypeInfo(type);
            if (!known) {
                return false;
            }
            size_t all = kind == ONNX_TENSOR_ELEMENT_DATA_TYPE_INT64 ? 8 : 4;
            for (int64_t& d : size) {
                d = d < 1 ? 1 : d;
                all *= static_cast<size_t>(d);
            }
            OrtValue* value;
            void* data;
            if (!good(api->CreateTensorAsOrtValue(own, size.data(), dims, kind, &value)) || !good(api->GetTensorMutableData(value, &data))) {
                return false;
            }
            std::memset(data, 0, all);
            state.push_back(value);
        }
        return true;
    }

    ~Network() {
        if (api != nullptr) {
            forget();
            if (memory != nullptr) api->ReleaseMemoryInfo(memory);
            if (session != nullptr) api->ReleaseSession(session);
            if (env != nullptr) api->ReleaseEnv(env);
        }
    }
};

Ear::Ear(const char* library, const void* model, size_t size) : net_(new Network) {
    void* lib = dlopen(library, RTLD_NOW | RTLD_LOCAL);
    auto base = lib == nullptr ? nullptr : reinterpret_cast<const OrtApiBase* (*)()>(dlsym(lib, "OrtGetApiBase"));
    if (base == nullptr) {
        const char* why = dlerror();
        net_->wrong = why == nullptr ? "no onnxruntime" : why;
        return;
    }
    net_->api = base()->GetApi(16);  // an old number, so that any newer onnxruntime fits
    const OrtApi* api = net_->api;
    if (api == nullptr) {
        net_->wrong = "this onnxruntime is too old";
        return;
    }
    OrtSessionOptions* options;
    if (!net_->good(api->CreateEnv(ORT_LOGGING_LEVEL_ERROR, "bolt", &net_->env)) || !net_->good(api->CreateSessionOptions(&options))) {
        return;
    }
    const bool made = net_->good(api->SetIntraOpNumThreads(options, 1)) && net_->good(api->SetInterOpNumThreads(options, 1)) && net_->good(api->CreateSessionFromArray(net_->env, model, size, options, &net_->session));
    api->ReleaseSessionOptions(options);
    if (!made || !net_->good(api->CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &net_->memory))) {
        return;
    }
    if (!net_->names(true, net_->in, net_->in_names) || !net_->names(false, net_->out, net_->out_names)) {
        return;
    }
    if (net_->in.size() != net_->out.size()) {
        net_->wrong = "not a network of ours";
        return;
    }
    ready_ = net_->empty();
    again();
}

Ear::~Ear() = default;

const std::string& Ear::wrong() const { return net_->wrong; }

/** Start as if nothing had been heard yet. */
void Ear::again() {
    if (ready_) {
        ready_ = net_->empty();
    }
    sound_.assign(WINDOW / 2 - SHIFT / 2, 0.f);  // the first moment lies in the middle of the first window
    pitches_.clear();
    asleep_ = false;
    room_ = 1.f;
    quiet_ = 0;
}

/** Has it been quiet for some time? In a silent room the network then rests, which saves most of the battery. */
bool Ear::is_quiet(const int16_t* sound, int count) {
    double sum = 0;
    for (int i = 0; i < count; i++) {
        sum += static_cast<double>(sound[i]) * sound[i];
    }
    const float loud = static_cast<float>(std::sqrt(sum / std::max(count, 1)) / 32768);
    room_ = std::min(loud, room_ * (1 + 0.2f * count / Pitches::RATE) + 1e-6f);  // falls at once, grows by a fifth in a second
    quiet_ = loud > std::max(room_ * 1.5f, 0.0003f) ? 0 : quiet_ + count;
    return quiet_ > 3 * Pitches::RATE / 2;
}

/** Asleep it only keeps the newest sound, and leaves all the arithmetic for the moment it wakes up. */
void Ear::drop_old() {
    const long known = static_cast<long>(pitches_.size()) / Pitches::BINS;
    const long waiting = sound_.size() < WINDOW ? 0 : static_cast<long>(sound_.size() - WINDOW) / SHIFT + 1;
    const long much = std::max(0L, known + waiting - KEPT), first = std::min(much, known);
    pitches_.erase(pitches_.begin(), pitches_.begin() + first * Pitches::BINS);
    sound_.erase(sound_.begin(), sound_.begin() + (much - first) * SHIFT);
}

/** Listen to a bit more. How sure it is, for every 40 ms that is new: 0 to 1. Mostly nothing, as it works in steps of 0.32 s. */
std::vector<float> Ear::hear(const int16_t* sound, int count) {
    std::vector<float> sure;
    for (int i = 0; i < count; i++) {
        sound_.push_back(sound[i] / 32768.f);
    }
    if (is_quiet(sound, count)) {
        asleep_ = true;
        drop_old();
        return sure;
    }
    if (asleep_) {  // what it remembers is from long ago
        asleep_ = false;
        ready_ = net_->empty();
    }
    size_t at = 0;
    float numbers[Pitches::BINS];
    for (; at + WINDOW <= sound_.size(); at += SHIFT) {
        to_pitches_.read(sound_.data() + at, numbers);
        pitches_.insert(pitches_.end(), numbers, numbers + Pitches::BINS);
    }
    sound_.erase(sound_.begin(), sound_.begin() + static_cast<long>(at));
    while (ready_ && pitches_.size() >= static_cast<size_t>(LOOK * Pitches::BINS)) {
        const OrtApi* api = net_->api;
        const int64_t shape[] = {1, LOOK, Pitches::BINS};
        OrtValue* x = nullptr;
        ready_ = net_->good(api->CreateTensorWithDataAsOrtValue(net_->memory, pitches_.data(), LOOK * Pitches::BINS * sizeof(float), shape, 3,
                                                               ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, &x));
        if (!ready_) {
            break;
        }
        std::vector<const OrtValue*> in{x};
        in.insert(in.end(), net_->state.begin(), net_->state.end());
        std::vector<OrtValue*> out(net_->out.size(), nullptr);
        ready_ = net_->good(api->Run(net_->session, nullptr, net_->in_names.data(), in.data(), in.size(), net_->out_names.data(), out.size(), out.data()));
        api->ReleaseValue(x);
        if (!ready_) {
            break;
        }
        net_->forget();
        net_->state.assign(out.begin() + 1, out.end());
        OrtTensorTypeAndShapeInfo* info = nullptr;
        size_t many = 0;
        void* said = nullptr;
        ready_ = net_->good(api->GetTensorTypeAndShape(out[0], &info)) && net_->good(api->GetTensorShapeElementCount(info, &many)) &&
                 net_->good(api->GetTensorMutableData(out[0], &said));
        if (ready_) {
            const float* news = static_cast<const float*>(said);
            sure.insert(sure.end(), news, news + many);
        }
        api->ReleaseTensorTypeAndShapeInfo(info);
        api->ReleaseValue(out[0]);
        pitches_.erase(pitches_.begin(), pitches_.begin() + STEP * Pitches::BINS);
    }
    return sure;
}
