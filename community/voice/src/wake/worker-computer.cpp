// Offline CPU detector for openWakeWord features and the SpeechKit Hey Computer classifier.
// No audio devices, network calls, shell commands, or audio files.
#include <onnxruntime_cxx_api.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <string>

using namespace std;
namespace fs = std::filesystem;

struct Model {
    Ort::Session session;
    Ort::AllocatorWithDefaultOptions allocator;
    Ort::AllocatedStringPtr input, output;
    Ort::MemoryInfo cpu = Ort::MemoryInfo::CreateCpu(OrtArenaAllocator, OrtMemTypeDefault);
    Model(Ort::Env &env, Ort::SessionOptions &opts, const fs::path &path)
        : session(env, path.c_str(), opts),
          input(session.GetInputNameAllocated(0, allocator)),
          output(session.GetOutputNameAllocated(0, allocator)) {}

    template<size_t N>
    void apply(array<float,N> &in, initializer_list<int64_t> dimensions, float *out, size_t count) {
        auto x = Ort::Value::CreateTensor<float>(cpu, in.data(), N, dimensions.begin(), dimensions.size());
        const char *from = input.get(), *to = output.get();
        auto y = session.Run(Ort::RunOptions{nullptr}, &from, &x, 1, &to, 1);
        if (y[0].GetTensorTypeAndShapeInfo().GetElementCount()!=count)
            throw runtime_error("Unexpected model output size");
        std::copy_n(y[0].template GetTensorData<float>(), count, out);
    }
};

int main(int argc, char **argv) try {
    const bool test = argc == 2 && string(argv[1]) == "--test-scores";
    if (argc > 1 && !test) return 2;
    ios_base::sync_with_stdio(false);
    cin.tie(nullptr);
    auto root=fs::canonical(argv[0]).parent_path()/"models";
    Ort::Env env(ORT_LOGGING_LEVEL_ERROR, "wake");
    Ort::SessionOptions opts;
    opts.SetIntraOpNumThreads(1);
    opts.SetInterOpNumThreads(1);
    opts.SetExecutionMode(ORT_SEQUENTIAL);
    opts.SetGraphOptimizationLevel(GraphOptimizationLevel::ORT_ENABLE_ALL);
    Model spectrum(env, opts, root/"melspectrogram.onnx");
    Model encoder(env, opts, root/"embedding_model.onnx");
    Model wake(env, opts, root/"hey_computer.onnx");
    array<int16_t,1280> samples{};
    array<float,1280+480> signal{};
    array<float,76*32> mel{};
    array<float,16*96> features{};
    // Fill the feature history with silence so the first word can be heard immediately.
    auto advance = [&]() {
        move(signal.begin()+1280,signal.end(),signal.begin());
        copy(samples.begin(),samples.end(),signal.begin()+480);
        move(mel.begin()+8*32,mel.end(),mel.begin());
        auto start=mel.end()-8*32;
        spectrum.apply(signal,{1,1760},start,8*32);
        for (auto p=start;p!=mel.end();++p) *p=max(1.5f,*p/10.f+2.f);
        move(features.begin()+96,features.end(),features.begin());
        encoder.apply(mel,{1,76,32,1},features.end()-96,96);
        float confidence;
        wake.apply(features,{1,16,96},&confidence,1);
        return confidence;
    };
    for(int i=0;i<26;i++) advance();
    cout<<"READY"<<endl;
    int cooldown=0, pending=0;
    size_t frame=0;
    while (cin.read(reinterpret_cast<char*>(samples.data()),sizeof samples)){
        float score=advance();
        if(test) cerr<<++frame<<' '<<score<<'\n';
        if(cooldown) { --cooldown; continue; }
        if (!pending && score >= .32f) pending=1;
        if (pending && --pending == 0) {
            cout<<"WAKE"<<endl;
            cooldown=25;
        }
    }
    return cin.bad()?1:0;
} catch(const exception &e) {
    cerr << "Wake detector: " << e.what() << '\n';
    return 1;
}
