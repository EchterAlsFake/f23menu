"""Explicit, verified downloads. Normal app launches do not run the installer."""

import hashlib
import json
import os
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local/share") / "f23menu" / "models-v1"
CACHE = Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache") / "f23menu"
MANIFEST = json.loads(Path(__file__).with_name("assets.json").read_text())
PAIRS = {"de_en": "German → English", "en_de": "English → German"}
LANGS = {
    "auto": "Auto",
    "en": "English",
    "de": "German",
    "uk": "Ukrainian",
    "fr": "French",
    "es": "Spanish",
    "it": "Italian",
    "pl": "Polish",
    "ru": "Russian",
}
PARTS = (
    "model/config.json",
    "model/shared_vocabulary.json",
    "model/model.bin",
    "sentencepiece.model",
)


class Problem(Exception):
    """An error with safe, actionable text for the UI."""


def required(action, pair):
    if action in ("dictate", "audio"):
        return ["speech"]
    if action == "ocr":
        return ["ocr"]
    return ["ocr", pair] if action == "translate" else [pair]


def available(group):
    return all((ROOT / path).is_file() for path in MANIFEST[group]["files"])


def check(action, pair):
    for group in required(action, pair):
        if not available(group):
            raise Problem(
                f"Missing local model. Run f23menu setup {group} in a terminal, then try again."
            )


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verified_copy(url, path, sha, local=None):
    if path.is_file() and digest(path) == sha:
        return
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        target = Path(tmp) / "download"
        if local:
            shutil.copyfile(local, target)
        else:
            print("Downloading", path.name, flush=True)
            with urllib.request.urlopen(url, timeout=90) as stream, target.open("wb") as out:
                if not stream.url.startswith("https://"):
                    raise Problem("Download redirected away from HTTPS")
                shutil.copyfileobj(stream, out)
        if digest(target) != sha:
            raise Problem(f"Checksum mismatch for {path.name}. Check the model revision.")
        target.replace(path)


def install(group, whisper=None):
    spec = MANIFEST[group]
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    print("Checking", group, flush=True)
    if group not in PAIRS:
        for name, asset in spec["files"].items():
            local = whisper / Path(name).name if whisper and name.startswith("small/") else None
            verified_copy(asset["url"], ROOT / name, asset["sha256"], local)
        return
    if all(
        (ROOT / name).is_file() and digest(ROOT / name) == sha
        for name, sha in spec["files"].items()
    ):
        return
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        path = Path(temp) / f"translate-{group}-1_3.argosmodel"
        verified_copy(spec["url"], path, spec["sha256"])
        with zipfile.ZipFile(path) as archive:
            for part in PARTS:
                name = f"{group}/{part}"
                output = ROOT / name
                output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                stage = Path(temp) / "file"
                with archive.open(f"{path.stem}/{part}") as stream, stage.open("wb") as out:
                    shutil.copyfileobj(stream, out)
                if digest(stage) != spec["files"][name]:
                    raise Problem(f"Checksum mismatch for {name}")
                stage.replace(output)


def private_runtime():
    """Scope OpenVINO's telemetry opt-out to the inference process only."""
    home = CACHE / "runtime"
    intel = home / "intel"
    intel.mkdir(mode=0o700, parents=True, exist_ok=True)
    (intel / "openvino_telemetry").write_text("0")
    os.environ["HOME"] = str(home)
