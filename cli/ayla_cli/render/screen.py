"""Full-screen text renderer for the human REPL.

The model-facing MCP tools always receive Page snapshots, never ANSI. This
module is only for an interactive terminal: it uses the alternate screen,
clears and repaints the complete Page on every command, and restores the
terminal on exit.

Phase 2 adds :class:`HotRedraw`: when the runtime exposes a change listener
(`add_change_listener(cb)` / `remove_change_listener(cb)`) a full-screen REPL
repaints the current Page after WS/state changes.  Updates are coalesced over a
~200 ms window so a burst of WS frames costs one repaint.  Line/pipe mode
(`--plain`, redirected stdout) never auto-appends anything.
"""
from __future__ import annotations

import os
import shutil
import sys
import threading
from datetime import datetime
from typing import Any, Callable, TextIO

from ..models import Page
from .text import render_repl_chrome, render_repl_page

ENTER_ALT = "\x1b[?1049h"
LEAVE_ALT = "\x1b[?1049l"
HIDE_CURSOR = "\x1b[?25l"
SHOW_CURSOR = "\x1b[?25h"
CLEAR = "\x1b[2J\x1b[H"

# Preferred listener names, most specific first, so the shell works with both
# the runtime-pages implementation and older/newer callback spellings.
_ADD_LISTENER_NAMES = (
    "add_change_listener",
    "add_change_callback",
    "register_change_listener",
    "on_change",
    "subscribe_change",
)
_REMOVE_LISTENER_NAMES = (
    "remove_change_listener",
    "remove_change_callback",
    "unregister_change_listener",
    "unsubscribe_change",
)


def _default_clock() -> str:
    return datetime.now().strftime("%H:%M:%S")


def _first_callable(obj: Any, names: tuple[str, ...]) -> Callable[..., Any] | None:
    for name in names:
        candidate = getattr(obj, name, None)
        if callable(candidate):
            return candidate
    return None


def enable_windows_ansi(stream: TextIO) -> bool:
    """Best-effort enable VT processing on Windows 10+ consoles."""
    if os.name != "nt":
        return True
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        enable_vt = 0x0004
        if mode.value & enable_vt:
            return True
        return bool(kernel32.SetConsoleMode(handle, mode.value | enable_vt))
    except Exception:
        return False


def _first_separator_index(lines: list[str], status_idx: int) -> int | None:
    for index, line in enumerate(lines[:status_idx]):
        stripped = line.strip()
        if len(stripped) >= 2 and set(stripped) <= {"─", "-"}:
            return index
    return None


def fit_lines(
    lines: list[str],
    max_lines: int,
    *,
    header_count: int | None = None,
) -> list[str]:
    """Crop a rendered page to the terminal height.

    All chrome above the body (screen header, nav, home's 群切换/子群切换/群页切换,
    subheader and the 群页 tab strip) is kept; only the body is cropped.  The
    status block is always kept at the bottom.

    `header_count` is supplied by the full-screen renderer from
    `render_repl_chrome(.);` without it, the fallback keeps every line before the
    first separator (the Phase-1 behaviour that never hid home headers).
    """
    max_lines = max(1, int(max_lines))
    if len(lines) <= max_lines:
        return list(lines)

    status_idx = None
    for index, line in enumerate(lines):
        if line.startswith("── 状态"):
            status_idx = index
            break
    if status_idx is None:
        return lines[: max_lines - 1] + ["…"]

    if header_count is None:
        detected = _first_separator_index(lines, status_idx)
        header_count = detected if detected is not None else min(3, max(1, max_lines // 4))
    header_count = max(1, min(int(header_count), status_idx))

    status = lines[status_idx:]
    status_count = min(len(status), max(2, max_lines // 3))
    status = status[-status_count:]

    header = list(lines[:header_count])
    header_budget = max(1, max_lines - len(status) - 1)
    if len(header) > header_budget:
        # Very short terminal: keep the top context line plus the bottom of
        # the chrome (which contains the tab strip) instead of losing tabs.
        if header_budget <= 1:
            header = header[:1]
        else:
            header = header[:1] + header[-(header_budget - 1):]
        return (header + status)[:max_lines]

    body = lines[header_count:status_idx]
    out = list(header)
    available = max_lines - len(header) - len(status)
    if body and available >= 1:
        out.append("…")
        body_count = available - 1
        if body_count > 0:
            out.extend(body[-body_count:])
    out.extend(status)
    return out[:max_lines]


class FullScreen:
    """Alternate-screen full-page text repainter."""

    def __init__(self, stream: TextIO | None = None, *, force: bool = False):
        self.stream = stream or sys.stdout
        self.force = bool(force)
        self.enabled = self.force or bool(getattr(self.stream, "isatty", lambda: False)())
        self._entered = False
        self._io_lock = threading.RLock()

    def enter(self) -> None:
        if not self.enabled:
            return
        if not enable_windows_ansi(self.stream) and not self.force:
            self.enabled = False
            return
        with self._io_lock:
            self.stream.write(ENTER_ALT + HIDE_CURSOR + CLEAR)
            self.stream.flush()
            self._entered = True

    def leave(self) -> None:
        with self._io_lock:
            if not self._entered:
                return
            try:
                self.stream.write(SHOW_CURSOR + LEAVE_ALT)
                self.stream.flush()
            finally:
                self._entered = False

    def prompt(self, text: str = "> ") -> None:
        """Re-print the input prompt (used after a background hot redraw)."""
        with self._io_lock:
            self.stream.write(text)
            self.stream.flush()

    def draw(self, page: Page) -> None:
        with self._io_lock:
            if not self.enabled:
                self.stream.write(render_repl_page(page) + "\n")
                self.stream.flush()
                return
            columns, rows = shutil.get_terminal_size((100, 30))
            width = max(20, int(columns))
            lines = render_repl_page(page, width=width).splitlines() or [""]
            chrome_count = len(render_repl_chrome(page, width=width))
            lines = fit_lines(lines, max(1, int(rows) - 1), header_count=chrome_count)
            self.stream.write(CLEAR + "\n".join(lines) + "\n" + SHOW_CURSOR)
            self.stream.flush()


class HotRedraw:
    """Bridge runtime change callbacks to coalesced full-screen repaints.

    Inactive (a no-op) when the screen is not a full-screen renderer, or when
    the runtime exposes no change listener.  That preserves Phase 1 behaviour
    for `--plain`, pipes and MCP.

    The callback may fire on a WS thread; actual drawing happens on a dedicated
    daemon worker.  Rapid callbacks are debounced by `interval` seconds so a
    burst produces one repaint of the *current* page.

    A `tick_interval` (default 1s) repaints the current page even when no WS
    event arrives, so the status-bar clock advances while the user sits at the
    prompt.  Line/pipe mode is still inert.
    """

    def __init__(
        self,
        runtime: Any,
        screen: FullScreen,
        *,
        interval: float = 0.2,
        tick_interval: float = 1.0,
        read_page: Callable[[], Page] | None = None,
        prompt: str | None = "> ",
        clock: Callable[[], str] | None = None,
    ):
        self.runtime = runtime
        self.screen = screen
        self.interval = max(0.0, float(interval))
        self.tick_interval = max(0.01, float(tick_interval))
        self._clock = clock or _default_clock
        self._read_page = read_page or getattr(runtime, "read", None)
        self._prompt = prompt
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._awaiting = threading.Event()
        self._thread: threading.Thread | None = None
        self._draw_count = 0
        self._draw_lock = threading.Lock()
        self._listener: Callable[..., Any] | None = None
        self._unsubscribe: Callable[[], None] | None = None

    # -- public surface ----------------------------------------------------
    @property
    def active(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def draw_count(self) -> int:
        return self._draw_count

    def start(self) -> "HotRedraw":
        if not getattr(self.screen, "enabled", False):
            # Line/pipe mode: never auto-append.
            return self
        if not callable(self._read_page):
            return self
        adder = _first_callable(self.runtime, _ADD_LISTENER_NAMES)
        if adder is None:
            return self
        listener = self._on_change
        try:
            result = adder(listener)
        except TypeError:
            return self
        except Exception:
            return self
        if callable(result) and result is not listener:
            # Some runtimes return an unsubscribe closure; runtime-pages
            # returns the registered callback itself, so only keep a distinct
            # callable as the unsubscribe hook.
            self._unsubscribe = result  # type: ignore[assignment]
        self._listener = listener
        self._thread = threading.Thread(
            target=self._run, name="ayla-hot-redraw", daemon=True
        )
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        thread = self._thread
        self._thread = None
        if thread is not None:
            thread.join(timeout=2.0)
        remover = _first_callable(self.runtime, _REMOVE_LISTENER_NAMES)
        if remover is not None and self._listener is not None:
            try:
                remover(self._listener)
            except Exception:
                pass
        elif self._unsubscribe is not None:
            try:
                self._unsubscribe()
            except Exception:
                pass
        self._listener = None
        self._unsubscribe = None

    def set_awaiting_input(self, awaiting: bool) -> None:
        """Track whether the REPL is blocked on `input()`."""
        if awaiting:
            self._awaiting.set()
        else:
            self._awaiting.clear()

    # -- internals ---------------------------------------------------------
    def _on_change(self, *_args: Any, **_kwargs: Any) -> None:
        self._wake.set()

    def _run(self) -> None:
        while not self._stop.is_set():
            changed = self._wake.wait(timeout=self.tick_interval)
            if self._stop.is_set():
                return
            if changed:
                # Debounce: sleep one interval, letting more callbacks coalesce.
                if self._stop.wait(self.interval):
                    return
                self._wake.clear()
            try:
                page = self._read_page()  # type: ignore[misc]
            except Exception:
                continue
            if not changed:
                # Periodic clock tick: the clock lives on the page status bar,
                # which otherwise only refreshes on a command.
                status = getattr(page, "status", None)
                if status is not None:
                    try:
                        status.clock = str(self._clock())
                    except Exception:
                        pass
            try:
                with self._draw_lock:
                    self.screen.draw(page)
                    self._draw_count += 1
                if self._prompt and self._awaiting.is_set():
                    prompt = getattr(self.screen, "prompt", None)
                    if callable(prompt):
                        prompt(self._prompt)
            except Exception:
                # A repaint failure must never kill the input loop.
                continue


__all__ = [
    "FullScreen",
    "HotRedraw",
    "fit_lines",
    "enable_windows_ansi",
    "ENTER_ALT",
    "LEAVE_ALT",
    "CLEAR",
]
