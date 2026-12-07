"""Run the original COBOL with GnuCOBOL (`cobc`), when it is installed.

    macOS:  brew install gnucobol        Ubuntu: sudo apt-get install gnucobol

LegacyLift's reference interpreter is used when cobc is not available. CI installs
GnuCOBOL and checks that both give identical output on every generated test case.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path


def available() -> bool:
    return shutil.which("cobc") is not None


class CompiledProgram:
    def __init__(self, source: str, name: str = "PROG"):
        if not available():
            raise RuntimeError("GnuCOBOL (cobc) is not installed")
        self._dir = tempfile.TemporaryDirectory()
        src = Path(self._dir.name) / f"{name}.cbl"
        src.write_text(source)
        self.exe = Path(self._dir.name) / name
        proc = subprocess.run(["cobc", "-x", "-o", str(self.exe), str(src)], capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"cobc failed: {proc.stderr.strip()}")

    def run(self, inputs: list[str], timeout: float = 10.0) -> list[str]:
        proc = subprocess.run([str(self.exe)], input="\n".join(inputs) + "\n", capture_output=True, text=True,
                              timeout=timeout)
        return proc.stdout.splitlines()

    def close(self):
        self._dir.cleanup()
