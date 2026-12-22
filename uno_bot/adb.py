"""Minimal ADB transport for the Waydroid UNO! session."""

from __future__ import annotations

import shutil
import struct
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SERIAL = "192.168.240.112:5555"


class ADBError(RuntimeError):
    pass


def default_adb_path() -> str:
    local = PROJECT_ROOT / "tools" / "platform-tools" / "adb"
    if local.exists():
        return str(local)
    found = shutil.which("adb")
    if found:
        return found
    raise ADBError("adb binary not found (tools/platform-tools/adb or PATH)")


def parse_raw_screencap(data: bytes) -> np.ndarray:
    """Parse `adb exec-out screencap` raw output (12-byte header + RGBA)."""
    if len(data) < 12:
        raise ADBError(f"screencap too short: {len(data)} bytes")
    w, h, fmt = struct.unpack("<III", data[:12])
    if fmt != 1:
        raise ADBError(f"unsupported screencap format {fmt}")
    if (w, h) != (2880, 1729):
        raise ADBError(f"unexpected screen size {w}x{h} (expected 2880x1729)")
    need = 12 + w * h * 4
    if len(data) < need:
        raise ADBError(f"truncated screencap: {len(data)} < {need}")
    arr = np.frombuffer(data[12:need], dtype=np.uint8).reshape(h, w, 4)
    return cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR)


class ADB:
    def __init__(self, serial: str = DEFAULT_SERIAL, adb_path: str | None = None) -> None:
        self.serial = serial
        self.adb_path = adb_path or default_adb_path()

    # ------------------------------------------------------------- low level
    def _run(self, args: list[str], timeout: float = 15.0, check: bool = True) -> subprocess.CompletedProcess:
        try:
            proc = subprocess.run(
                [self.adb_path, "-s", self.serial, *args],
                capture_output=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise ADBError(f"adb {' '.join(args)} timed out after {timeout}s") from exc
        if check and proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="replace").strip()
            raise ADBError(f"adb {' '.join(args)} failed: {err}")
        return proc

    def connect(self) -> str:
        """Ensure the device is connected and authorized; returns device state."""
        state = self.state()
        if state != "device":
            subprocess.run([self.adb_path, "connect", self.serial], capture_output=True, timeout=10)
            for _ in range(5):
                time.sleep(0.6)
                state = self.state()
                if state == "device":
                    break
        if state != "device":
            raise ADBError(
                f"Waydroid device {self.serial} is '{state or 'missing'}', expected 'device'. "
                "Make sure `waydroid show-full-ui` is running and ADB debugging is authorized."
            )
        return state

    def state(self) -> str:
        try:
            out = subprocess.run(
                [self.adb_path, "devices"], capture_output=True, timeout=10
            ).stdout.decode("utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            return ""
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0] == self.serial:
                return parts[1]
        return ""

    def shell(self, *args: object, timeout: float = 15.0) -> str:
        proc = self._run(["shell", *[str(a) for a in args]], timeout=timeout)
        return proc.stdout.decode("utf-8", errors="replace")

    def tap(self, x: float, y: float) -> None:
        self.shell("input", "tap", int(round(x)), int(round(y)))

    def swipe(self, x1: float, y1: float, x2: float, y2: float, ms: int = 350) -> None:
        self.shell("input", "swipe", int(round(x1)), int(round(y1)), int(round(x2)), int(round(y2)), int(ms))

    def keyevent(self, code: str | int) -> None:
        self.shell("input", "keyevent", str(code))

    def screencap_raw(self, timeout: float = 12.0) -> np.ndarray:
        """Fast raw screenshot (~0.45 s vs ~1.5 s for PNG)."""
        try:
            proc = subprocess.run(
                [self.adb_path, "-s", self.serial, "exec-out", "screencap"],
                capture_output=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            raise ADBError("screencap timed out") from exc
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="replace").strip()
            raise ADBError(f"screencap failed: {err}")
        return parse_raw_screencap(proc.stdout)
