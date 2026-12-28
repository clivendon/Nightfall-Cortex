// Local streaming Silero VAD. Raw PCM on stdin only, no audio devices.
#include <onnxruntime_cxx_api.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <stdexcept>
#include <sys/resource.h>
#include <sys/prctl.h>

int main(int argc, char **argv) try {
    if (argc != 1) return 2;
    rlimit no_core{0,0};
    setrlimit(RLIMIT_CORE, &no_core);
    prctl(PR_SET_DUMPABLE, 0);
    const auto path = std::filesystem::canonical(argv[0]).parent_path() / "silero_vad_16k_op15.onnx";
    Ort::Env env(ORT_LOGGING_LEVEL_ERROR, "LarpVoice");
    Ort::SessionOptions opts;
    opts.SetIntraOpNumThreads(1);
    opts.SetInterOpNumThreads(1);
    opts.SetExecutionMode(ORT_SEQUENTIAL);
    opts.SetGraphOptimizationLevel(GraphOptimizationLevel::ORT_ENABLE_ALL);
    Ort::Session session(env, path.c_str(), opts);
    auto cpu = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);
    Ort::AllocatorWithDefaultOptions alloc;
    auto output = session.GetOutputNameAllocated(0,alloc);
    auto next_state = session.GetOutputNameAllocated(1,alloc);
    const char *out_names[] = {output.get(), next_state.get()};
    const char *in_names[] = {"input", "state", "sr"};
    int64_t rate = 16000;
    constexpr size_t history=64, step=512;
    std::array<float,history + step> window{};
    std::array<float,256> state{};
    const int64_t dims[] = {1,int64_t(window.size())}, state_dims[] = {2,1,128};
    Ort::Value inputs[] = {
        Ort::Value::CreateTensor<float>(cpu,window.data(),window.size(),dims,2),
        Ort::Value::CreateTensor<float>(cpu,state.data(),state.size(),state_dims,3),
        Ort::Value::CreateTensor<int64_t>(cpu,&rate,1,nullptr,0)
    };
    if (session.GetInputCount() != 3 || session.GetOutputCount() != 2) throw std::runtime_error("Unexpected model signature");
    auto step_score = [&](){
        auto out = session.Run(Ort::RunOptions{nullptr},in_names,inputs,3,out_names,2);
        if (out[0].GetTensorTypeAndShapeInfo().GetElementCount()!=1 ||
            out[1].GetTensorTypeAndShapeInfo().GetElementCount()!=state.size()) throw std::runtime_error("Invalid model output");
        const float score = *out[0].GetTensorData<float>();
        if (!std::isfinite(score)) throw std::runtime_error("Invalid speech probability");
        std::copy_n(out[1].GetTensorData<float>(),state.size(),state.begin());
        std::copy_n(window.begin()+step,history,window.begin());
        return std::clamp(score,0.f,1.f);
    };
    // Warm up without changing the initial recurrent state.
    step_score();
    state.fill(0.f);
    std::setvbuf(stdout,nullptr,_IONBF,0);
    std::puts("READY");
    size_t pending = 0;
    std::array<int16_t,1280> pcm{};
    for (;;) {
        const auto n = std::fread(pcm.data(),1,sizeof(pcm),stdin);
        if (!n && std::feof(stdin)) return 0;
        if (n!=sizeof(pcm)) throw std::runtime_error("Incomplete 2560-byte s16le frame");
        float peak=0.f;
        for (const auto sample:pcm) {
            window[history + pending++] = sample/32768.f;
            if (pending == step) {
                peak = std::max(peak,step_score());
                pending=0;
            }
        }
        std::printf("%.7f\n",peak);
    }
} catch (const std::exception &e) {
    std::fprintf(stderr,"vad: %s\n",e.what());
    return 1;
}
