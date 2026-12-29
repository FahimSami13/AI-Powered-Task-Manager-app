// A small door between Python (taskmanager/talker.py) and llama.cpp, which runs the language model on the phone itself.
#include "llama.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstring>
#include <mutex>
#include <string>
#include <vector>

enum { NOTHING, JOINER, LETTER };

struct Talker {
    llama_model * model = nullptr;
    llama_context * ctx = nullptr;
    llama_batch_ext * batch = nullptr;
    llama_sampler * dice = nullptr;
    std::vector<llama_token> read; // what it has in its head now
    int left = 0;                  // so many more pieces may come
    std::atomic<bool> stop{false};
    std::vector<char> may[2];      // which pieces may be said in English and in Bangla
    std::vector<char> leans;       // what must come before a piece that starts with a Bangla sign: NOTHING if none is needed
    int tongue = 0;
    int before = NOTHING;          // how the last piece ended
};

static const int AT_ONCE = 64; // small, so that it stops soon when asked to

static bool take_in(Talker * t, const llama_token * tokens, int n) {
    for (int done = 0; done < n;) {
        const int now = std::min(AT_ONCE, n - done);
        llama_batch_ext_clear(t->batch);
        for (int i = 0; i < now; i++) {
            const int32_t at = llama_batch_ext_add_token(t->batch, 0, tokens[done + i]);
            const llama_pos pos = (llama_pos) t->read.size() + i;
            llama_batch_ext_set_pos(t->batch, at, &pos);
        }
        llama_batch_ext_set_output_logits(t->batch, now - 1, true);
        if (t->stop) return false; // what it has read until now stays in its head
        if (llama_process(t->ctx, LLAMA_PROCESS_TYPE_DECODE, t->batch) != 0) {
            llama_memory_clear(llama_get_memory(t->ctx), true); // it may have taken in half of it
            t->read.clear();
            return false;
        }
        t->read.insert(t->read.end(), tokens + done, tokens + done + now);
        done += now;
    }
    return true;
}

// Plain spoken words only: no stars, lists, smileys or letters of a third language.
static bool sayable(const char * s, int n, bool bangla) {
    for (int i = 0; i < n;) {
        const unsigned char c = s[i];
        const int long_ = c < 0x80 ? 1 : c >= 0xf0 ? 4 : c >= 0xe0 ? 3 : c >= 0xc0 ? 2 : 0;
        if (!long_ || i + long_ > n) return false; // a part of a letter
        unsigned u = long_ == 1 ? c : c & (0xff >> (long_ + 1));
        for (int k = 1; k < long_; k++) u = u << 6 | (s[i + k] & 0x3f);
        i += long_;
        const bool letter = (u >= 'a' && u <= 'z') || (u >= 'A' && u <= 'Z') || (u >= 0xc0 && u <= 0xff);
        const bool bangla_letter = (u >= 0x980 && u <= 0x9ff) || u == 0x964 || u == 0x200c || u == 0x200d;
        const bool sign = (u < 0x80 && (strchr("\n 0123456789.,?!'\"-:;%/$", (int) u) && u)) || u == 0x2018 || u == 0x2019 ||
                          u == 0x201c || u == 0x201d || u == 0x2013 || u == 0x2014 || u == 0x2026 || u == 0xb0;
        if (!(sign || (bangla ? bangla_letter : letter))) return false;
    }
    return n > 0;
}

// The letter of three bytes at s, or 0.
static unsigned letter_at(const char * s, int n) {
    if (n < 3 || ((unsigned char) s[0] & 0xf0) != 0xe0) return 0;
    return (s[0] & 0x0f) << 12 | (s[1] & 0x3f) << 6 | (s[2] & 0x3f);
}

// A Bangla vowel sign or hasanta comes after a letter, perhaps with a joiner between them, and a joiner only after a letter.
static int leaning(const char * s, int n) {
    const unsigned u = letter_at(s, n);
    if (u == 0x200c || u == 0x200d) return LETTER;
    return (u >= 0x981 && u <= 0x983) || (u >= 0x9bc && u <= 0x9cd) || u == 0x9d7 || u == 0x9e2 || u == 0x9e3 ? JOINER : NOTHING;
}

static int ending(const char * s, int n) {
    const unsigned u = letter_at(s + n - 3, n < 3 ? 0 : 3);
    return u == 0x200c || u == 0x200d ? JOINER : u >= 0x981 && u <= 0x9e3 ? LETTER : NOTHING;
}

static void learn_letters(Talker * t) {
    const llama_vocab * words = llama_model_get_vocab(t->model);
    const int n = llama_vocab_n_tokens(words);
    char piece[256];
    for (int b = 0; b < 2; b++) t->may[b].assign(n, 0);
    t->leans.assign(n, 0);
    for (int i = 0; i < n; i++) {
        const int long_ = llama_token_to_piece(words, i, piece, sizeof(piece), 0, false);
        const bool end = llama_vocab_is_eog(words, i);
        for (int b = 0; b < 2; b++) t->may[b][i] = end || (long_ > 0 && sayable(piece, long_, b));
        t->leans[i] = long_ > 0 ? leaning(piece, long_) : NOTHING;
    }
}

extern "C" {

__attribute__((visibility("default"))) void talker_close(Talker * t) {
    if (!t) return;
    if (t->dice) llama_sampler_free(t->dice);
    if (t->batch) llama_batch_ext_free(t->batch);
    if (t->ctx) llama_free(t->ctx);
    if (t->model) llama_model_free(t->model);
    delete t;
}

// fast: twice as quick at reading, for as much memory again as the file is long.
__attribute__((visibility("default"))) Talker * talker_open(const char * file, int threads, int room, int fast) {
    static std::once_flag once;
    std::call_once(once, [] {
        llama_log_set([](ggml_log_level, const char *, void *) {}, nullptr);
        llama_backend_init();
    });
    Talker * t = new Talker;
    llama_model_params m = llama_model_default_params();
    m.n_gpu_layers = 0;
    m.use_extra_bufts = fast != 0;
    t->model = llama_model_load_from_file(file, m);
    if (t->model) {
        llama_context_params c = llama_context_default_params();
        c.n_ctx = room;
        c.n_batch = c.n_ubatch = AT_ONCE;
        c.n_threads = c.n_threads_batch = threads;
        c.swa_full = true; // so that it can go back to an earlier point and go on from there
        t->ctx = llama_init_from_model(t->model, c);
    }
    if (!t->ctx) {
        talker_close(t);
        return nullptr;
    }
    t->batch = llama_batch_ext_init(t->ctx);
    learn_letters(t);
    return t;
}

// Reads the text, except for the beginning that it still knows from last time. How many pieces were new,
// -1 for a fault or when it was stopped, -2 if this is more than it can have in its head.
__attribute__((visibility("default"))) int talker_read(Talker * t, const char * text, int limit, float heat, unsigned seed, int bangla) {
    const llama_vocab * words = llama_model_get_vocab(t->model);
    const int length = (int) strlen(text);
    std::vector<llama_token> tokens(length + 8);
    const int n = llama_tokenize(words, text, length, tokens.data(), (int) tokens.size(), true, true);
    if (n <= 0) return -1;
    if (n + limit > (int) llama_n_ctx(t->ctx)) return -2;
    tokens.resize(n);
    size_t same = 0;
    while (same < t->read.size() && same + 1 < tokens.size() && t->read[same] == tokens[same]) same++;
    llama_memory_t memory = llama_get_memory(t->ctx);
    if (same < t->read.size() && !llama_memory_seq_rm(memory, 0, (llama_pos) same, -1)) {
        llama_memory_clear(memory, true); // some models can only forget everything
        same = 0;
    }
    t->read.resize(same);
    t->stop = false;
    t->left = limit;
    t->tongue = bangla ? 1 : 0;
    t->before = NOTHING;
    if (t->dice) llama_sampler_free(t->dice);
    t->dice = llama_sampler_chain_init(llama_sampler_chain_default_params());
    llama_sampler_chain_add(t->dice, llama_sampler_init_top_k(40));
    llama_sampler_chain_add(t->dice, llama_sampler_init_penalties(llama_vocab_n_tokens(words), 96, 1.08f, 0, 0));
    llama_sampler_chain_add(t->dice, llama_sampler_init_top_p(.9f, 1));
    llama_sampler_chain_add(t->dice, llama_sampler_init_temp(heat));
    llama_sampler_chain_add(t->dice, llama_sampler_init_dist(seed));
    return take_in(t, tokens.data() + same, n - (int) same) ? n - (int) same : -1;
}

// The next few letters into out. Their number, 0 at the end, or -1 for a fault.
__attribute__((visibility("default"))) int talker_next(Talker * t, char * out, int size) {
    if (t->left <= 0 || t->stop || !t->dice || t->read.empty()) return 0;
    const llama_vocab * words = llama_model_get_vocab(t->model);
    float * chance = llama_get_logits_ith(t->ctx, -1);
    const std::vector<char> & may = t->may[t->tongue];
    for (size_t i = 0; i < may.size(); i++) if (!may[i] || t->leans[i] > t->before) chance[i] = -INFINITY;
    const llama_token next = llama_sampler_sample(t->dice, t->ctx, -1);
    if (llama_vocab_is_eog(words, next)) return t->left = 0;
    t->left--;
    if (!take_in(t, &next, 1)) return t->stop ? 0 : -1;
    const int n = llama_token_to_piece(words, next, out, size, 0, false);
    if (n > 0) t->before = ending(out, n);
    return n;
}

// Puts what it has read in a file, so that the next start need not read it again. 1 if that worked.
__attribute__((visibility("default"))) int talker_keep(Talker * t, const char * file) {
    return !t->read.empty() && llama_state_seq_save_file(t->ctx, file, 0, t->read.data(), t->read.size()) > 0;
}

// How many pieces it knows again, or 0 when the file is of no use.
__attribute__((visibility("default"))) int talker_recall(Talker * t, const char * file) {
    std::vector<llama_token> tokens(llama_n_ctx(t->ctx));
    size_t n = 0;
    llama_memory_clear(llama_get_memory(t->ctx), true);
    t->read.clear();
    if (!llama_state_seq_load_file(t->ctx, file, 0, tokens.data(), tokens.size(), &n) || !n) {
        llama_memory_clear(llama_get_memory(t->ctx), true);
        return 0;
    }
    t->read.assign(tokens.begin(), tokens.begin() + n);
    return (int) n;
}

// From any thread.
__attribute__((visibility("default"))) void talker_stop(Talker * t) {
    t->stop = true;
}

}
