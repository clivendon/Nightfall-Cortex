#include "whisper.h"
#include <algorithm>
#include <clocale>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <cwchar>
#include <filesystem>
#include <memory>
#include <string>
#include <vector>
#include <sys/resource.h>
#include <sys/prctl.h>
#include <unistd.h>

// One short mono PCM utterance arrives on stdin. Never open an audio device.
static int fail(const char *msg) {
    std::fprintf(stderr, "transcribe: %s\n", msg);
    return 1;
}

static void log_errors(enum ggml_log_level level, const char *msg, void *) {
    if (level == GGML_LOG_LEVEL_ERROR) std::fputs(msg, stderr);
}

static std::string clean(const std::string &s) {
    std::mbstate_t state{};
    std::string out;
    bool space = false;
    for (size_t i=0; i < s.size();) {
        wchar_t c = 0;
        auto n = std::mbrtowc(&c, s.data()+i, s.size()-i, &state);
        if (n == size_t(-1) || n == size_t(-2)) {
            state = {};
            ++i;
            continue;
        }
        if (n == 0) { ++i; continue; }
        if (c <= 32 || c == 127) {
            space = !out.empty();
        } else {
            if (space) out += ' ';
            out.append(s, i, n);
            space = false;
        }
        i += n;
    }
    return out;
}

int main(int argc, char **argv) {
    const bool confirming = argc==2 && std::string(argv[1])=="--confirmation";
    if (argc != 1 && !confirming) return fail("feed mono 16 kHz signed 16-bit little-endian PCM through stdin");
    rlimit limit{0,0};
    setrlimit(RLIMIT_CORE, &limit);
    prctl(PR_SET_DUMPABLE, 0);
    setpriority(PRIO_PROCESS, 0, 10);
    std::setlocale(LC_CTYPE, "C.UTF-8");
    constexpr size_t rate = 16000, max_samples = 30 * rate;
    std::vector<int16_t> raw(max_samples+1);
    size_t bytes = std::fread(raw.data(), 1, raw.size()*2, stdin);
    if (std::ferror(stdin)) return fail("input error");
    if (bytes > max_samples*2) return fail("utterance exceeds 30 seconds");
    if (bytes & 1) return fail("partial sample");
    if (bytes < rate/3) return 0;
    raw.resize(bytes/2);
    std::vector<float> pcm;
    pcm.reserve(raw.size());
    double sum = 0;
    for (int16_t x : raw) {
        float v = float(x) / 32768.f;
        pcm.push_back(v);
        sum += v*v;
    }
    // Reject quiet/silent input before loading the model.
    if (sum / pcm.size() < 1e-6) return 0;
    // Reject stationary background noise before adding any padding.
    std::vector<double> windows;
    for (size_t pos = 0; pos+320 <= pcm.size(); pos += 320) {
        double power = 0;
        for (size_t i = pos; i < pos+320; ++i) power += pcm[i]*pcm[i];
        windows.push_back(power);
    }
    std::sort(windows.begin(),windows.end());
    if (windows[windows.size()-3] < 2.50 * windows[windows.size()/5]) return 0;
    if (pcm.size() + 1600 < max_samples) pcm.insert(pcm.begin(),1600,0.f);
    const auto model = std::filesystem::canonical(argv[0]).parent_path() / "ggml-base.en.bin";
    whisper_log_set(log_errors, nullptr);
    ggml_log_set(log_errors, nullptr);
    auto config = whisper_context_default_params();
    config.use_gpu = false;
    using ctx_t = std::unique_ptr<whisper_context, decltype(&whisper_free)>;
    ctx_t ctx(whisper_init_from_file_with_params(model.c_str(),config), whisper_free);
    if (!ctx) return fail("could not load local English model");
    auto p = whisper_full_default_params(WHISPER_SAMPLING_GREEDY);
    p.n_threads = 3;
    p.language = "en";
    // A static vocabulary hint only. Never prime the decoder with a pending code.
    p.initial_prompt = confirming
        ? "Confirm number, reject number, cancel, repeat. One, two, three, four, five, six, seven, eight, nine."
        : "Hey Computer, tell Nightfall to check Discord, Steam, RAM, VRAM, GPU, CPU, FPS and storage. Jarvis. Nightfall Cortex status. Check permissions. Read the last answer.";
    p.print_progress = p.print_realtime = p.print_special = p.print_timestamps = false;
    p.no_context = p.no_timestamps = p.single_segment = true;
    p.suppress_blank = p.suppress_nst = true;
    p.greedy.best_of = 1;
    p.temperature_inc = 0;
    p.max_tokens = 192;
    // The encoder consumes one step per 20 ms. Allow a short tail on compact requests.
    p.audio_ctx = std::clamp(int((pcm.size()+319)/320) + 115, confirming ? 448 : 512, 1500);
    if (whisper_full(ctx.get(), p, pcm.data(), int(pcm.size())) != 0) {
        return fail("offline transcription failed");
    }
    std::string raw_text;
    for (int i=0; i < whisper_full_n_segments(ctx.get()); ++i) {
        if (whisper_full_get_segment_no_speech_prob(ctx.get(),i) < .70f) {
            raw_text += whisper_full_get_segment_text(ctx.get(),i);
        }
    }
    auto text = clean(raw_text);
    if (!text.empty()) std::puts(text.c_str());
    return 0;
}
