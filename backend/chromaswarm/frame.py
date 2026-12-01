"""The size pages are laid out at in the current run.

A visible Clone run uses the user's own browser view (measured once, kept in `CloneSource.viewport`): the tab
Chroma opens is never resized, so the hidden pages that read, measure and score use the same size and agree
with what the user sees on their device. Everything else (headless runs, tests, Creative) uses 1440×900.

Set per graph pass (`use`); a context variable, so sessions running side by side keep their own.
"""

from __future__ import annotations

from collections.abc import Sequence
from contextvars import ContextVar

DEFAULT = (1440, 900)
_size: ContextVar[tuple[int, int]] = ContextVar("chromaswarm_frame", default=DEFAULT)


def use(size: Sequence[int] | None) -> None:
    """Lay pages out at `size` (width, height) from here on; None = the default."""
    _size.set((int(size[0]), int(size[1])) if size else DEFAULT)


def width() -> int:
    return _size.get()[0]


def height() -> int:
    return _size.get()[1]


def viewport() -> dict[str, int]:
    return {"width": width(), "height": height()}
