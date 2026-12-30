"""T12: group syntax-highlight language names by their first letter.

Pure logic (no Qt imports). The Language menu uses it to build one sub-menu per
letter (``A`` -> ``AutoHotkey``, ...). Digits and symbols share a single
``#`` group so the menu stays A-Z plus one catch-all.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Sequence
from typing import TypeVar

#: group key for names that do not start with a latin letter.
OTHERS_GROUP = "#"

T = TypeVar("T")


def first_letter_group(name: str | None) -> str:
    """Group key for *name*: an uppercase latin letter, or :data:`OTHERS_GROUP`.

    Leading whitespace is ignored, case is folded, and empty / whitespace-only /
    ``None`` input lands in ``#`` so callers never get a ``KeyError``.
    """
    if not name:
        return OTHERS_GROUP
    head = str(name).strip()
    if not head:
        return OTHERS_GROUP
    first = head[0]
    if first.isascii() and first.isalpha():
        return first.upper()
    return OTHERS_GROUP


def _sort_key(group: str) -> tuple[int, str]:
    """Letters A-Z first, the ``#`` catch-all last."""
    return (1, group) if group == OTHERS_GROUP else (0, group)


def group_by_first_letter(names: Sequence[str] | None) -> "OrderedDict[str, list[str]]":
    """Group *names* by their first letter, preserving input order.

    Keys are sorted A-Z then ``#``; values keep the original relative order of
    the names. Returns an empty mapping for ``None``/empty input.
    """
    buckets: dict[str, list[str]] = {}
    for name in names or ():
        bucket = first_letter_group(name)
        buckets.setdefault(bucket, []).append(name)
    result: "OrderedDict[str, list[str]]" = OrderedDict()
    for key in sorted(buckets, key=_sort_key):
        result[key] = buckets[key]
    return result


def group_items_by_first_letter(
    items: Sequence[T] | None, text: Callable[[T], str] | None = None
) -> "OrderedDict[str, list[T]]":
    """Like :func:`group_by_first_letter`, but group *items* by ``text(item)``.

    Used to group language ids by their display name, e.g.
    ``group_items_by_first_letter(["py", "cpp"], display_name)`` -> ``{C: ["cpp"], P: ["py"]}``.
    """
    render = text or (lambda value: str(value))
    buckets: dict[str, list[T]] = {}
    for item in items or ():
        bucket = first_letter_group(render(item))
        buckets.setdefault(bucket, []).append(item)
    result: "OrderedDict[str, list[T]]" = OrderedDict()
    for key in sorted(buckets, key=_sort_key):
        result[key] = buckets[key]
    return result