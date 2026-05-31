from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class ClickRegion:
    name: str
    x1: int
    y1: int
    x2: int
    y2: int
    is_back_region: bool = False

    @property
    def left(self) -> int:
        return min(self.x1, self.x2)

    @property
    def right(self) -> int:
        return max(self.x1, self.x2)

    @property
    def top(self) -> int:
        return min(self.y1, self.y2)

    @property
    def bottom(self) -> int:
        return max(self.y1, self.y2)

    def contains(self, x: int, y: int) -> bool:
        return self.left <= x <= self.right and self.top <= y <= self.bottom


class RegionMatcher:
    def __init__(self, regions: Iterable[ClickRegion] | None = None) -> None:
        self._regions = list(regions or [])

    @property
    def regions(self) -> list[ClickRegion]:
        return list(self._regions)

    def replace_regions(self, regions: Iterable[ClickRegion]) -> None:
        self._regions = list(regions)

    def match(self, x: int, y: int) -> ClickRegion | None:
        for region in self._regions:
            if region.contains(x, y):
                return region
        return None
