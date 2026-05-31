from __future__ import annotations

import ctypes
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from regions import ClickRegion, RegionMatcher


TARGET_CATEGORY_WINDOW_TITLE = "냉장고 | LG전자 | 공식몰 LGE.COM - Chrome"


try:
    from pynput import mouse
except ImportError:  # pragma: no cover - exercised by manual startup path
    mouse = None


@dataclass(frozen=True)
class ClickEvent:
    timestamp: datetime
    x: int
    y: int
    button: str
    window_title: str
    element_name: str
    is_back_click: bool
    variant: str
    session_name: str


@dataclass(frozen=True)
class WindowTitleEvent:
    timestamp: datetime
    previous_window_title: str
    window_title: str
    is_back_navigation: bool
    variant: str
    session_name: str


ActivityEvent = ClickEvent | WindowTitleEvent


def get_active_window_title() -> str:
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        length = user32.GetWindowTextLengthW(hwnd)
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        return buffer.value
    except Exception:
        return ""


def is_back_mouse_button(button_name: str) -> bool:
    normalized = button_name.lower()
    return normalized in {"button.x1", "x1", "button.button8", "button8"}


class ClickTracker:
    def __init__(
        self,
        on_event: Callable[[ClickEvent], None],
        region_matcher: RegionMatcher | None = None,
    ) -> None:
        self._on_event = on_event
        self._region_matcher = region_matcher or RegionMatcher()
        self._listener = None
        self._running = False
        self._paused = False
        self._session_name = ""
        self._variant = ""

    @property
    def running(self) -> bool:
        return self._running

    @property
    def paused(self) -> bool:
        return self._paused

    def set_regions(self, regions: list[ClickRegion]) -> None:
        self._region_matcher.replace_regions(regions)

    def start(self, session_name: str, variant: str) -> None:
        if mouse is None:
            raise RuntimeError("pynput is not installed. Run: pip install -r requirements.txt")
        if self._running:
            return

        self._session_name = session_name
        self._variant = variant
        self._paused = False
        self._running = True
        self._listener = mouse.Listener(on_click=self._handle_click)
        self._listener.start()

    def pause(self) -> None:
        if self._running:
            self._paused = True

    def resume(self) -> None:
        if self._running:
            self._paused = False

    def stop(self) -> None:
        self._running = False
        self._paused = False
        if self._listener is not None:
            self._listener.stop()
            self._listener = None

    def _handle_click(self, x: int, y: int, button: object, pressed: bool) -> None:
        if not pressed or not self._running or self._paused:
            return

        button_name = str(button)
        region = self._region_matcher.match(int(x), int(y))
        element_name = region.name if region else "unmapped"
        is_back_click = is_back_mouse_button(button_name) or bool(region and region.is_back_region)

        self._on_event(
            ClickEvent(
                timestamp=datetime.now(),
                x=int(x),
                y=int(y),
                button=button_name,
                window_title=get_active_window_title(),
                element_name=element_name,
                is_back_click=is_back_click,
                variant=self._variant,
                session_name=self._session_name,
            )
        )
