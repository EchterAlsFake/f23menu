import hashlib

import numpy as np
import pytest

from f23menu import desktop, models
from f23menu.speech import FRAME, FRAME_BYTES, Segments
from f23menu.vision import boxes


@pytest.mark.parametrize("value", ["0,0 30x20\n", "-120,7 200x51", "21,-85 15x1"])
def test_accept_multi_monitor(value):
    assert desktop.rectangle(value) == value.strip()


@pytest.mark.parametrize(
    "value", ["", "10,20 0x7", "image.png", "0,0 20x7; echo unexpected", "a,b 7x8"]
)
def test_invalid_regions(value):
    with pytest.raises(models.Problem):
        desktop.rectangle(value)


@pytest.fixture
def devices(monkeypatch):
    nodes = {
        "sources": [{"name": "mic", "index": 12}, {"name": "out.monitor", "index": 8}],
        "sinks": [{"name": "out", "monitor_source": "out.monitor"}],
        "source-outputs": [{"source": 8, "properties": {"application.process.id": "45"}}],
    }
    default = {"get-default-source": "mic", "get-default-sink": "out"}
    monkeypatch.setattr(desktop, "devices", nodes.__getitem__)
    monkeypatch.setattr(desktop, "run", lambda cmd, what: default[what])
    return nodes, default


def test_pin_to_output_and_fail_on_move(devices):
    nodes, _ = devices
    assert desktop.resolve(False).name == "mic"
    src = desktop.resolve(True)
    assert "--device=out.monitor" in src.arguments()
    desktop.guard(src, True, 45)
    nodes["source-outputs"][0]["source"] = 12
    with pytest.raises(models.Problem):
        desktop.guard(src, True, 45)


def test_never_substitute_sources(devices):
    nodes, default = devices
    default["get-default-source"] = "out.monitor"
    nodes["sinks"][0]["monitor_source"] = "mic"
    for output in (True, False):
        with pytest.raises(models.Problem):
            desktop.resolve(output)


def test_silence_and_short_noise_are_ignored():
    calls = []
    gate = Segments(
        lambda frame: float(bool(frame.any())), lambda *args: calls.append(args), True
    )
    gate.feed(bytes(FRAME_BYTES * 32) + b"\x01" * (FRAME_BYTES * 2))
    gate.finish()
    assert not calls


def test_chunk_boundaries_and_pre_roll():
    calls = []
    data = bytes(FRAME_BYTES * 15) + b"\x01" * (FRAME_BYTES * 5) + bytes(FRAME_BYTES * 20)
    gate = Segments(
        lambda frame: float(bool(frame.any())), lambda a, b: calls.append((a, b)), False
    )
    for i in range(0, len(data), 527):
        gate.feed(data[i : i + 527])
    gate.finish()
    assert len(calls) == 1 and not calls[0][1]
    audio = calls[0][0]
    assert not audio[: FRAME * 5].any()
    assert audio[FRAME * 5 :].any()


def test_continuous_speech_is_bounded_and_flushed():
    calls = []
    gate = Segments(lambda frame: 1, lambda a, b: calls.append((len(a), b)), True)
    gate.feed(bytes(FRAME_BYTES * 640 + 12))
    gate.finish()
    assert any(draft for _, draft in calls)
    assert [length for length, draft in calls if not draft] == [625 * FRAME, 16 * FRAME]


def test_box_order_bounds_and_noise():
    prob = np.zeros((100, 200), np.float32)
    prob[2:12, 60:95] = 1
    prob[3:12, 1:40] = 1
    prob[75:82, 80:90] = 1
    prob[50, 50] = 1
    rows = boxes(prob, 1, 200, 100)
    assert list(map(len, rows)) == [2, 1]
    assert rows[0][0][0] == 0 and rows[0][1][1] == 0


def test_invalid_model_does_not_replace_existing(tmp_path):
    old = tmp_path / "model"
    old.write_bytes(b"old")
    source = tmp_path / "download"
    source.write_bytes(b"new")
    with pytest.raises(models.Problem):
        models.verified_copy("", old, "invalid", source)
    assert old.read_bytes() == b"old"
    models.verified_copy("", old, hashlib.sha256(b"new").hexdigest(), source)
    assert old.read_bytes() == b"new"


def test_offline_start_without_model(monkeypatch, tmp_path):
    monkeypatch.setattr(models, "ROOT", tmp_path)
    for cmd in ("ocr", "translate", "dictate", "audio"):
        with pytest.raises(models.Problem, match="setup"):
            models.check(cmd, "de_en")
