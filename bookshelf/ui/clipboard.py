"""Copy text to the clipboard from inside curses."""

from __future__ import annotations

import base64
import os
import subprocess
import sys


def copy_text(text: str) -> str:
    """Copy *text* and return a short message that says what happened."""
    data = text.encode("utf-8")
    remote = os.environ.get("SSH_CONNECTION") or os.environ.get("SSH_TTY")
    try:
        if sys.platform == "darwin" and not remote:
            # pbcopy garbles non-ASCII text unless the locale is UTF-8.
            subprocess.run(
                ["pbcopy"], input=data, check=True, timeout=2,
                env={**os.environ, "LC_ALL": "en_US.UTF-8"},
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            return "Quote copied"
        # Terminals never answer OSC 52, so success cannot be confirmed.
        os.write(sys.__stdout__.fileno(), b"\x1b]52;c;" + base64.b64encode(data) + b"\a")
        return "Quote sent to the terminal's clipboard"
    except (OSError, subprocess.SubprocessError):
        return "Could not copy the quote"
