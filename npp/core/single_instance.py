"""Open-with single / multi instance policy (core, platform-agnostic).

The actual IPC uses Qt's :class:`QLocalServer` / :class:`QLocalSocket` (see
:mod:`npp.ui.single_instance`); this module only holds the policy constants,
the per-user socket-name derivation and the wire codec so they can be
unit-tested without a display server.
"""
from __future__ import annotations

import re

#: forward files to an already-running instance and exit (default).
OPEN_WITH_SINGLE = "single"
#: always start a new, independent instance.
OPEN_WITH_MULTI = "multi"

_OPEN_WITH_MODES = (OPEN_WITH_SINGLE, OPEN_WITH_MULTI)

#: the wire protocol is a single UTF-8 payload of newline-separated paths.
_ENCODING = "utf-8"


def normalize_open_with_mode(value: object) -> str:
    """Clamp any input to a valid Open-With mode (default: single)."""
    if isinstance(value, str):
        low = value.strip().lower()
        return low if low in _OPEN_WITH_MODES else OPEN_WITH_SINGLE
    return OPEN_WITH_SINGLE


def open_with_mode_label(value: object) -> str:
    """A human-readable label for a mode (for the preferences combo box)."""
    mode = normalize_open_with_mode(value)
    return {
        OPEN_WITH_SINGLE: "Single instance",
        OPEN_WITH_MULTI: "Multiple instances",
    }[mode]


def socket_name(app_name: str = "notepad-plus-plus", user: str = "") -> str:
    """A per-user local-socket name.

    ``QLocalServer`` names are namespace-based: on POSIX the name is a socket
    path under ``$XDG_RUNTIME_DIR`` (falling back to ``/tmp``), on Windows it
    is a named pipe.  Either way the name must be unique per user so two users
    on one machine never fight over the same server.  The user id is sanitised
    to characters that are safe in a file name / pipe name.
    """
    if not user:
        try:
            import getpass

            user = getpass.getuser() or "user"
        except Exception:
            user = "user"
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", user) or "user"
    return f"{app_name}-{safe}"


def encode_paths(paths: list[str]) -> bytes:
    """Encode file paths for the single-instance socket (newline separated).

    Empty / blank entries are dropped.  Paths containing a newline are not
    supported -- POSIX file names may legally contain ``\\n``, but the Open-With
    flow is driven by the OS shell / file manager, which never produces one.
    """
    return "\n".join(p for p in paths if p and p.strip()).encode(_ENCODING)


def decode_paths(data: bytes) -> list[str]:
    """Decode a payload into the list of file paths (blank entries dropped)."""
    return [ln for ln in data.decode(_ENCODING, "replace").split("\n") if ln and ln.strip()]
