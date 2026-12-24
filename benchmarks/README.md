# Reproduce the measurements

These are standalone research scripts. They use local files, print results to the terminal and never open live inputs. Run from the repository root. Place downloaded material in the ignored `fixtures/` and `models/` directories. Check model and data terms before use. The scripts do not install drivers or retrieve weights.

## Environments

The speech and OCR runs used CPython 3.14 with OpenVINO 2026.4.0, OpenVINO GenAI and Tokenizers 2026.4.0.0, NumPy 2.4.6, SciPy 1.18.1, Pillow 12.3.0 and PyYAML 6.0.3. The translation runs used a separate CPython 3.12 environment. The following commands assume those interpreters and pip are available.

```sh
python3.14 -m venv .venv-ov
.venv-ov/bin/python -m pip install openvino==2026.4.0 openvino-genai==2026.4.0.0 openvino-tokenizers==2026.4.0.0 numpy==2.4.6 scipy==1.18.1 Pillow==12.3.0 PyYAML==6.0.3
.venv-ov/bin/python -c 'import openvino as ov; print(ov.Core().available_devices)'
python3.12 -m venv .venv-mt
.venv-mt/bin/python -m pip install ctranslate2==4.9.4 sentencepiece==0.2.3 numpy==2.5.5
```

Check [driver support](https://github.com/intel/linux-npu-driver) for accelerated devices. Skip unavailable devices. Tests request the device directly and do not silently retry on CPU. The optional Linux busy counter reads accel0. On multi-accelerator systems verify that accel0 is the Intel NPU. Its counter covers all processes.

## Speech inputs

Use the full contents of each OpenVINO model revision, including tokenizers and generation configs. The reference runs used the following files.

| Local directory | Source revision |
| --- | --- |
| `models/base` | [Whisper Base FP16](https://huggingface.co/OpenVINO/whisper-base-fp16-ov/tree/84fbe975a79a8c996fd32c036558f29e2db6670f) |
| `models/small` | [Whisper Small FP16](https://huggingface.co/OpenVINO/whisper-small-fp16-ov/tree/2410d022171ca8a97343182f88eec8807a324db9) |
| `models/turbo` | [Whisper Large v3 Turbo INT8](https://huggingface.co/OpenVINO/whisper-large-v3-turbo-int8-ov/tree/b568445dd5dc8c695bde596f8acbb4694fd6ba64) |

Save the [whisper.cpp English sample](https://github.com/ggml-org/whisper.cpp/blob/6e4ab854f67f743900934a703d5603419384c961/samples/jfk.wav) as `fixtures/jfk.wav`. SHA-256 is `59dfb9a4acb36fe2a2affc14bacbee2920ff435cb13cc314a08c13f66ba7860e`. Use the original 16 kHz, mono, signed PCM16 file.

```sh
for model in base small turbo
do
  for device in CPU GPU NPU
  do
    .venv-ov/bin/python benchmarks/speech.py "models/$model" "$device" fixtures/jfk.wav
  done
done
```

The first call and initialization are reported separately from the warm runs. To check compilation, run the first command below twice with the same initially empty cache. Caches can use gigabytes. The original Turbo NPU run used an existing cache. The GPU and CPU comparisons and Small and Base NPU comparisons used no explicit cache. The timestamp test additionally checks five seconds of zeros and a two-second prefix of the fixture.

```sh
.venv-ov/bin/python benchmarks/speech.py models/small NPU fixtures/jfk.wav --cache .cache/small
.venv-ov/bin/python benchmarks/timestamps.py models/turbo fixtures/jfk.wav .cache/turbo
```

For German use [Google FLEURS by Conneau et al.](https://huggingface.co/datasets/google/fleurs) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Use [the pinned de_de directory](https://huggingface.co/datasets/google/fleurs/tree/70bb2e84b976b7e960aa89f1c648e09c59f894dd/data/de_de). Place `test.tsv` under `fixtures/de/`. Extract the original float WAVs from `audio/test.tar.gz` into `fixtures/de/test/`. The script selects the first twelve filenames in lexical order. The first is `10004059102127011984.wav` and the last is `10240730312646485406.wav`. Scoring uses the raw text in column three and applies the same normalization to both sides.

```sh
for model in base small turbo
do
  .venv-ov/bin/python benchmarks/german.py "models/$model" fixtures/de --cache ".cache/$model"
done
```

## Screen text inputs

Download `inference.onnx` from the [detector revision](https://huggingface.co/PaddlePaddle/PP-OCRv5_mobile_det_onnx/tree/e6f4fa85f00e168c862bc462aebca69eef9b3d3d). Download `inference.onnx` and `inference.yml` from the [recognizer revision](https://huggingface.co/PaddlePaddle/latin_PP-OCRv5_mobile_rec_onnx/tree/89d3a50e2c27e2e7cceeab0e944c25c807d5db4f). Rename the files in `models/ocr/` as shown.

| File | SHA-256 |
| --- | --- |
| `PP-OCRv5_mobile_det_onnx.onnx` | `a431985659dc921974177a95adcfbb90fd9e51989a5e04d70d0b75f597b6e61d` |
| `latin_PP-OCRv5_mobile_rec_onnx.onnx` | `7888113072263cb471b93f66dd5e2ad70548dc526fa1ace760d0d973dd121498` |
| `latin_PP-OCRv5_mobile_rec_onnx.yml` | `0bbe984570f597af3638e50bdf2e8276f3ab26a61966096538b3b0d1849f5c84` |

The OCR fixture is drawn in memory using Noto Sans Regular at 26 px. Font versions and rendering can change results. The reference font SHA-256 is `478c558ea716033cd60c03438f628dfa75694dcf6b5f6d505a2f05fd2b4f3823`.

```sh
for device in CPU GPU NPU
do
  .venv-ov/bin/python benchmarks/ocr.py models/ocr "$(fc-match -f '%{file}' 'Noto Sans')" "$device"
done
```

## Translation inputs

Use the [Argos package index](https://github.com/argosopentech/argospm-index/blob/main/index.json) entry for German to English 1.3. Verify that `translate-de_en-1_3.argosmodel` has SHA-256 `becc2b0011f8249fcb89be9ecb75ba0d876b1fab93c28ee6ff0420936897d637` before extracting the `model/` directory and `sentencepiece.model` into `models/translate-de_en-1_3/`. This test feeds each string directly to the packaged tokenizer and CTranslate2.

```sh
.venv-mt/bin/python benchmarks/translate.py models/translate-de_en-1_3
```

When reporting results, include exact versions, power mode, whether models were cached, the sample count and any failures. Use public fixtures only. [Reference results and caveats](../docs/results.md).
