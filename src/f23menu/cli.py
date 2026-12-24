"""Launcher, local setup and diagnostic commands."""

import argparse
import fcntl
import os
import shutil
import signal
import socket
import sys
import zipfile
from pathlib import Path

from . import models

ACTIONS = ("toggle", "menu", "translate", "ocr", "dictate", "audio", "quit")


def doctor():
    original = os.environ.get("HOME")
    models.private_runtime()
    import openvino as ov

    if original:
        os.environ["HOME"] = original

    from . import desktop

    ok = True
    print("OpenVINO", ov.__version__, "·", ", ".join(ov.Core().available_devices))
    for app in (
        "grim",
        "slurp",
        "wl-copy",
        "pactl",
        "parec",
        "hyprctl" if os.getenv("HYPRLAND_INSTANCE_SIGNATURE") else "loginctl",
    ):
        found = shutil.which(app) is not None
        print(app, "OK" if found else "missing")
        ok &= found
    for name in models.MANIFEST:
        ready = models.available(name)
        print(name, "ready" if ready else "missing")
        ok &= ready
    for output, name in [(False, "Microphone"), (True, "Output monitor")]:
        try:
            desktop.resolve(output)
            print(name, "available")
        except models.Problem as error:
            print(name, error)
            ok = False
    try:
        desktop.locked()
        print("Lock detection OK")
    except (models.Problem, ValueError, KeyError):
        print("Cannot verify desktop lock state")
        ok = False
    return int(not ok)


def launch(action):
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime:
        raise models.Problem("No XDG_RUNTIME_DIR. Run from a desktop session.")
    root = Path(runtime) / "f23menu"
    root.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        raise models.Problem("Unsafe runtime directory permissions.")
    address = str(root / "control")
    with (
        socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock,
        (root / "lock").open("a") as lock,
    ):
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            sock.sendto(action.encode(), address)
            return 0
        except (FileNotFoundError, ConnectionRefusedError):
            if action == "quit":
                return 0
        Path(address).unlink(missing_ok=True)
        sock.bind(address)
        fcntl.flock(lock, fcntl.LOCK_UN)
        from PySide6.QtCore import QSocketNotifier, QTimer
        from PySide6.QtWidgets import QApplication

        from .controller import Controller

        app = QApplication(["f23menu"])
        app.setApplicationName("f23menu")
        app.setDesktopFileName("f23menu")
        app.setQuitOnLastWindowClosed(False)
        controller = Controller()
        incoming = QSocketNotifier(sock.fileno(), QSocketNotifier.Read)

        def receive():
            cmd = sock.recv(64).decode("ascii", errors="replace")
            if cmd in ACTIONS:
                controller.command(cmd)

        incoming.activated.connect(receive)
        signal.signal(signal.SIGTERM, lambda *_: app.quit())
        signal.signal(signal.SIGINT, lambda *_: app.quit())
        pulse = QTimer()
        pulse.timeout.connect(lambda: None)
        pulse.start(500)
        QTimer.singleShot(0, lambda: controller.command(action))
        return app.exec()


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description="Offline screen and speech tools for Wayland")
    parser.add_argument(
        "action", nargs="?", choices=(*ACTIONS, "setup", "doctor"), default="toggle"
    )
    parser.add_argument("pack", choices=["all", *models.MANIFEST], default="all", nargs="?")
    parser.add_argument(
        "--whisper-dir",
        type=Path,
        help="Use a matching local OpenVINO Whisper Small FP16 revision during setup",
    )
    parser.add_argument(
        "--prepare",
        action="store_true",
        help="Compile speech model during setup (can take several minutes)",
    )
    args = parser.parse_args()
    if args.action != "setup" and (args.pack != "all" or args.whisper_dir or args.prepare):
        parser.error("model options require setup")
    try:
        if args.action == "doctor":
            return doctor()
        if args.action == "setup":
            groups = list(models.MANIFEST) if args.pack == "all" else [args.pack]
            for group in groups:
                models.install(group, args.whisper_dir)
            if args.prepare and "speech" in groups:
                models.private_runtime()
                from .speech import Whisper

                models.CACHE.mkdir(parents=True, exist_ok=True)
                print("Compiling Whisper. First setup can take several minutes.", flush=True)
                print("Prepared", Whisper().device)
            print("Local models ready.")
            return 0
        return launch(args.action)
    except (OSError, models.Problem, zipfile.BadZipFile) as error:
        print(f"f23menu: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
