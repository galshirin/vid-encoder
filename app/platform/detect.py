from __future__ import annotations

import sys
from functools import lru_cache
from typing import Union

from app.platform.macos import MacOSPlatform
from app.platform.windows import WindowsPlatform

Platform = Union[MacOSPlatform, WindowsPlatform]


@lru_cache(maxsize=1)
def get_platform() -> Platform:
    if sys.platform == "win32":
        return WindowsPlatform()
    if sys.platform == "darwin":
        return MacOSPlatform()
    # Dev / CI on Linux: reuse Mac-style POSIX roots without native dialogs.
    return MacOSPlatform()
