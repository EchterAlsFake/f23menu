"""Wayland and PipeWire-Pulse adapters. Device selection always fails closed."""

import json
import os
import re
import subprocess
from dataclasses import dataclass

from .models import Problem


def run(*cmd):
    try:
        return subprocess.check_output(
            cmd, stderr=subprocess.DEVNULL, timeout=1.5, text=True
        ).strip()
    except (OSError, subprocess.SubprocessError) as e:
        raise Problem(f"Cannot reach {cmd[0]}. Check your desktop session.") from e


def locked():
    if os.getenv("HYPRLAND_INSTANCE_SIGNATURE"):
        return json.loads(run("hyprctl", "-j", "locked"))["locked"]
    return (
        run(
            "loginctl",
            "show-session",
            os.getenv("XDG_SESSION_ID") or "self",
            "-p",
            "LockedHint",
            "--value",
        )
        != "no"
    )


def rectangle(raw):
    value = raw.strip()
    if not re.fullmatch(r"-?\d+,-?\d+ [1-9]\d*x[1-9]\d*", value):
        raise Problem("Select an area by dragging across the text.")
    return value


@dataclass(frozen=True)
class Source:
    name: str
    index: int
    label: str

    def arguments(self):
        return [
            "--raw",
            "--format=s16le",
            "--rate=16000",
            "--channels=1",
            "--latency-msec=100",
            "--client-name=f23menu",
            "--stream-name=f23menu",
            "--property=node.dont-reconnect=true",
            "--property=stream.dont-remix=false",
            "--device=" + self.name,
        ]


def devices(kind):
    return json.loads(run("pactl", "-f", "json", "list", kind))


def resolve(output):
    sources = devices("sources")
    if output:
        sink = run("pactl", "get-default-sink")
        name = next((s["monitor_source"] for s in devices("sinks") if s["name"] == sink), None)
    else:
        name = run("pactl", "get-default-source")
    for s in sources:
        if s["name"] != name:
            continue
        props = s.get("properties", {})
        monitor = (
            name.endswith(".monitor")
            or props.get("device.class") == "monitor"
            or props.get("media.class") == "Audio/Sink"
        )
        if output != monitor:
            break
        label = s.get("description") or name
        return Source(name, s["index"], label.removeprefix("Monitor of "))
    raise Problem(
        "Choose a playback device with an output monitor."
        if output
        else "Select a microphone as the default input in your audio settings."
    )


def guard(source, output, pid):
    if resolve(output) != source:
        raise Problem("Audio device changed. Recording stopped.")
    streams = [
        s
        for s in devices("source-outputs")
        if str(s.get("properties", {}).get("application.process.id")) == str(pid)
    ]
    if not streams or any(str(s["source"]) != str(source.index) for s in streams):
        raise Problem("Audio routing changed. Recording stopped.")
