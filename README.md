# f23menu

One keyboard shortcut for local screen translation, OCR, dictation and playback captions on Linux. Built for Hyprland and PipeWire with an optional Intel NPU. No account or API key. Model downloads are an explicit setup step.

<img src="docs/menu.png" alt="The four keyboard actions and language selectors in f23menu" width="370"> <img src="docs/translate.png" alt="A captured German dialog, editable original and English translation" width="440">

## Using the menu

Press the Copilot key or your own shortcut. Choose a letter or use the arrow keys and Enter. Opening the menu starts no capture.

| Key | Action | What happens |
| --- | --- | --- |
| **T** | Translate screen | Drag across German or English text. See the crop, edit OCR mistakes, translate again and copy either version. |
| **C** | Copy text | Select a region of a PDF, paused video or app. Check the recognized text before copying or saving it. |
| **D** | Dictate | Wait for **Recording**, then speak into the default microphone. Press the shortcut again to stop and review the draft. |
| **A** | Transcribe output | Read captions from the default playback device, including apps playing through headphones. Press the shortcut again to stop and review. |

Set the translation direction and speech language at the bottom of the menu. Auto detection works best on longer phrases. For short utterances, select a language. Press **Ctrl+Enter** to copy a reviewed result. **Escape** dismisses the window and discards the current session. You can drag the header to move the panel.

## Install

The reference platform is x86-64 Arch Linux on Hyprland with PipeWire, WirePlumber and the PulseAudio compatibility service. The UI uses Qt 6. Other Wayland compositors need support for grim and slurp, a configurable shortcut and a working session lock query. No background service is required.

On an existing Arch PipeWire desktop, install the command-line dependencies and [uv](https://docs.astral.sh/uv/).

```sh
sudo pacman -S --needed git uv grim slurp wl-clipboard libpulse
git clone https://github.com/EchterAlsFake/f23menu.git
cd f23menu
uv sync --frozen --python 3.13
.venv/bin/f23menu setup --prepare
.venv/bin/f23menu doctor
.venv/bin/f23menu
```

Setup verifies model downloads with SHA-256. Allow about 800 MiB of model storage plus dependencies and compiled caches. First compilation can take several minutes. For an Intel NPU, install the [Intel Linux NPU driver and firmware](https://github.com/intel/linux-npu-driver) for your distribution. The launcher can also run on CPU.

For just one feature, use `f23menu setup speech`, `f23menu setup ocr` or `f23menu setup de_en` / `en_de`. Screen translation requires OCR and one translation pack. Other features remain available when a pack is missing.

### Bind the Copilot key

Create a launcher link from the project root. Keep the checkout and its virtual environment in place.

```sh
mkdir -p ~/.local/bin
ln -s "$PWD/.venv/bin/f23menu" ~/.local/bin/f23menu
```

Add the following to your Hyprland Lua configuration or DMS `binds-user.lua` file.

```lua
hl.bind("SUPER + SHIFT + code:201", hl.dsp.exec_cmd("~/.local/bin/f23menu toggle"))
```

The [standard Copilot chord](https://xkeyboard-config.pages.freedesktop.org/website/blog/2-44-release/) is Super + Shift + F23. Check your keyboard with `wev` if it differs. Any shortcut can launch `f23menu toggle`. Use `f23menu translate`, `ocr`, `dictate` or `audio` to skip the menu. Run `f23menu quit` to exit immediately.

Optional launcher files live in [packaging](packaging). Install the desktop entry in `~/.local/share/applications` and the SVG in `~/.local/share/icons/hicolor/scalable/apps`. Make sure the desktop session can find the executable or set an absolute path in the entry.

## Privacy and limitations

- Capture starts only on a selected action. Screenshots and audio pass through memory. The app saves reviewed text only on request. Clipboard managers can retain copied content. Obtain permission before transcribing other people.
- **Output includes every app routed to the chosen device.** Dictation and playback use separate sources. A change to the default device or stream route ends recording. The app checks for lock and suspend while recording. A session is limited to one hour. Discarding an active session loses its draft.
- The inference worker stays available between actions. After two minutes with the panel closed, the app exits. Only language preferences are saved in settings. Downloads and caches live under the XDG data and cache directories for f23menu.
- The screen recognizer is for horizontal Latin-script text. Small type, columns, blur, names, code and numbers need review. Speech results appear at pauses, with draft captions during longer phrases on accelerated devices. Expect errors on overlapping speech, background noise and abrupt language changes.
- The project uses [Whisper Small FP16](https://huggingface.co/OpenVINO/whisper-small-fp16-ov), [Silero VAD](https://github.com/snakers4/silero-vad), [PP-OCRv5](https://github.com/PaddlePaddle/PaddleOCR), [Argos language packs](https://github.com/argosopentech/argospm-index) and [CTranslate2](https://github.com/OpenNMT/CTranslate2). Weights are downloaded separately. See the [asset manifest](src/f23menu/assets.json) for exact sources and digests.

## Troubleshooting

Run `f23menu doctor` to check model availability, OpenVINO devices, capture tools and audio sources. It never opens a recording stream. Rerun setup to verify or repair model files. If a hardware backend fails, quit and launch with an explicit CPU choice.

```sh
f23menu quit
F23MENU_OCR_DEVICE=CPU F23MENU_SPEECH_DEVICE=CPU f23menu
```

Both default to NPU and fall back to CPU on model initialization failure. Translation uses CPU. CPU mode waits for longer pauses and skips partial drafts to reduce latency. The panel follows the system palette. Set `F23MENU_THEME=dark` or `light` at launch to override it.

## Development

Run `uv run pytest -q`, `uv run ruff check .` and `uv run ruff format --check .`. Tests use simulated inputs without accessing a display, microphone or downloaded models. Hardware tests are documented separately. Please report issues with synthetic inputs, removing personal data and identifiers.

[Performance and known driver issues](docs/results.md) · [Benchmark scripts](benchmarks/README.md) · [Productivity research](docs/product.md)

Licensed under the [GNU General Public License v3.0 only](LICENSE). Third-party libraries, models and datasets retain their own licenses.
