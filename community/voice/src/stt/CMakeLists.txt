cmake_minimum_required(VERSION 3.18)
project(larpvoice_stt LANGUAGES C CXX)
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
foreach(feature WHISPER_BUILD_EXAMPLES WHISPER_BUILD_SERVER WHISPER_BUILD_TESTS
                WHISPER_CURL GGML_CURL GGML_OPENMP GGML_CUDA GGML_BLAS GGML_VULKAN
                GGML_OPENCL GGML_CCACHE GGML_BUILD_TESTS GGML_BUILD_EXAMPLES)
  set(${feature} OFF CACHE BOOL "" FORCE)
endforeach()
add_subdirectory("${WHISPER_SOURCE}" upstream EXCLUDE_FROM_ALL)
add_executable(transcribe transcribe.cpp)
target_compile_features(transcribe PRIVATE cxx_std_17)
target_link_libraries(transcribe PRIVATE whisper)
