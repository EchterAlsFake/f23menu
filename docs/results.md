# Zenbook S 14 measurements

**Release defaults.** Use Whisper Small FP16 and PP-OCRv5 on the NPU with CPU fallback. Translate on CPU. The exploratory benchmarks below include faster or more accurate candidates that failed repeatability tests during integration.

A newly compiled Turbo INT8 pipeline on this host repeatedly failed during inference with a Level Zero fence synchronization error. The earlier Turbo measurements came from a pre-existing, working cache. Small passed with both fresh and reused caches and transcribed speech through isolated PipeWire microphone and output routes. Five seconds of silence are now gated before decoding.

On Arc 140V, reloading the compiled GPU detector caused text on the right half of a synthetic screen to disappear. NPU reloads retained the full lines on light and dark backgrounds. GPU disk caching is disabled for OCR. These observations apply to the tested stack.

## Why this split?

The UX5406SA tested here has 32 GB of shared system memory and an Intel Core Ultra 7 258V. [Intel specifies](https://www.intel.com/content/www/us/en/products/sku/240957/intel-core-ultra-7-processor-258v-12m-cache-up-to-4-80-ghz/specifications.html) 47 peak INT8 TOPS for the NPU, 64 for Arc 140V and 115 across the platform. Each number describes a peak operation rate. Application latency depends on model structure, precision, memory traffic, host work and compilation.

Arch Linux 7.3.8-arch1-1 exposed PCI device 8086:643e through intel_vpu and /dev/accel/accel0. The installed [Intel NPU driver](https://github.com/intel/linux-npu-driver/blob/main/docs/overview.md) was 1.39.1 and the compiler package was 2026.44. The system OpenVINO 2026.5.1 and the tested Python stack 2026.4.0 both enumerated CPU, GPU and NPU. The NPU advertised FP16 and INT8.

[OpenVINO’s NPU documentation](https://docs.openvino.ai/2026/openvino-workflow/running-inference/inference-devices-and-modes/npu-device.html) covers model caching and support for bounded dynamic shapes on Lunar Lake with appropriate drivers. Fixed OCR shapes were used here. [Selected compressed language models](https://docs.openvino.ai/2026/openvino-workflow-generative/inference-with-genai/inference-with-genai-on-npu.html) can also run, subject to model, context and memory constraints. No chatbot, embedding model or vision-language model was timed.

## Speech

One public 11.00-second English speech recording. Each device was requested explicitly. Warm wall time is the median of five calls to OpenVINO GenAI after one initial call. Lower is better.

| Whisper model | CPU | Arc GPU | Intel NPU | NPU busy time during NPU run |
| --- | ---: | ---: | ---: | ---: |
| Base FP16 | 799 ms | 254 ms | **141 ms** | 84 ms |
| Small FP16 | 3,339 ms | 605 ms | **267 ms** | 206 ms |
| Large v3 Turbo INT8 | 7,822 ms | **461 ms** | 477 ms | 412 ms |

Turbo’s GPU and NPU medians were close, with overlapping ranges. Median process CPU time per call was **131 ms on the NPU route versus 517 ms on the GPU route**. CPU time is summed across threads. The NPU route leaves the graphics engine available for the compositor and video. Concurrent playback performance and battery savings need separate tests.

The kernel’s device-wide NPU busy counter advanced on the NPU runs and showed zero median change on the CPU and GPU runs. This supports actual accelerator use. Capture, signal processing, tokenization and orchestration can still involve the CPU. Five runs in one session on battery in quiet mode are insufficient for a universal ranking. These are OpenVINO comparisons, with no tuning against other CPU or GPU runtimes.

### German quality check

The first 12 German test WAVs by filename from [Google FLEURS](https://huggingface.co/datasets/google/fleurs) supplied 181.56 seconds of read speech and 294 reference words. Each clip was transcribed once after a warm-up, forcing German. Count word substitutions, insertions and deletions relative to the reference, after Unicode case folding and splitting on non-word characters. Numbers, compounds and spelling variants can affect this score.

| Model on NPU | Word edits | Sample word error rate | Total model time | Median per clip |
| --- | ---: | ---: | ---: | ---: |
| Base FP16 | 53 | 18.0% | 2.71 s | 194 ms |
| Small FP16 | 25 | 8.5% | 5.24 s | 370 ms |
| Large v3 Turbo INT8 | 10 | **3.4%** | 7.24 s | 540 ms |

Turbo made 15 fewer edits than Small at about two extra seconds for the set. A second Turbo run produced the same 10 edits. These results cover a small convenience sample. They cannot establish accuracy for actual lectures, names, mixed languages, noisy microphones or simultaneous speakers.

### Startup, timestamps and silence

- Small took 52.37 s to initialize without an explicit application cache. In a separate pair of runs, creating a new 915 MiB cache took 35.05 s and reopening it took 1.06 s. First generation after reopening took another 435 ms. A pre-existing Turbo cache occupied about 2 GiB and opened in 1.23 s. Setup and the first call must be visible to the user.
- The [Whisper pipeline](https://openvinotoolkit.github.io/openvino.genai/docs/use-cases/speech-recognition/) returned a single segment for the English clip on both Small and Turbo. Turbo reported 0–10.4 s and Small 0–11.0 s. A segment timestamp alone cannot provide accurate word-level seeking.
- Both models emitted **“you” for five seconds of all-zero input** with English forced and timestamps off. Use speech detection before decoding and test real pauses and background sounds. This simple failure makes unconditional automatic pasting a bad default.
- Warm inference excludes model startup, audio recording, end-of-speech detection, caption stabilization, clipboard handling and rendering. A three-minute live talk still takes three minutes.

## Screen text

The [PP-OCRv5 mobile detector](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_det_onnx) and [Latin recognizer](https://huggingface.co/PaddlePaddle/latin_PP-OCRv5_mobile_rec_onnx) ran on a synthetic 640 × 512 page with eight lines. Each entry is the median of ten warm runs.

| Inference task | CPU | Arc GPU | Intel NPU |
| --- | ---: | ---: | ---: |
| Detector, one page | 72.5 ms | **4.0 ms** | 7.6 ms |
| Recognizer, eight known crops processed sequentially | 145.2 ms | **11.0 ms** | 27.5 ms |

The recognizer received the known line rectangles independently of detector output. This does not measure box extraction, reading order, real screenshots or the complete capture path. All three devices matched seven lines exactly and read `0x80070005` as `Ox80070005`. Always keep the image available for comparison. An exact-code mode should highlight ambiguous characters and let the user decide.

## Translation

An [Argos](https://github.com/argosopentech/argos-translate) German-to-English 1.3 package ran directly through [CTranslate2](https://opennmt.net/CTranslate2/performance.html) on four CPU threads with INT8 weights. The package loaded in 0.31 s. Across eight fixed inputs the median of the per-input warm medians was **16.2 ms** with greedy decoding and **25.7 ms** with beam size four. Each input had one initial and five measured calls. This included tokenization, translation and detokenization of clean text.

“Änderungen speichern?” became “Save changes?” The model translated “Übernehmen” as “Takeover” in a context where the button should read “Apply.” A larger beam did not fix that ambiguity. Add context and a UI glossary before adding a heavier model. Translation was tested separately from OCR and in one direction only. For speech translation, transcribe first and then translate the text. [Whisper Turbo is intended for transcription](https://github.com/openai/whisper#available-models-and-languages).

[Repeat the measurements](../benchmarks/README.md) · [Read the product proposal](product.md)
