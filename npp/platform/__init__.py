"""Platform service bundle factory.

Selects the concrete implementation based on the running OS. All UI code and
domain services depend only on the :class:`PlatformServices` aggregate and the
interfaces in :mod:`npp.platform.interfaces`.
"""
from __future__ import annotations

import sys

from .interfaces import *  # noqa: F401,F403


def create_services(app_name: str = "notepad-plus-plus"):
    """Return a :class:`PlatformServices` bundle for the current OS."""
    if sys.platform == "win32":
        from .win32 import create_services as _create

        bundle = _create(app_name)
        from .interfaces import PlatformServices

        return PlatformServices(**bundle)
    # Linux and macOS share the POSIX implementations.
    from .posix import create_services as _create

    return _create(app_name)
