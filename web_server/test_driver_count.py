"""count_matches 的单元测试。

它决定“自愈出的 selector 能否写回用例”，一旦算错，
要么把所有唯一 selector 误判为歧义（功能不可用），要么放过真正的歧义（写坏用例）。
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


class _FakeLocator:
    def __init__(self, n):
        self._n = n

    def count(self):
        if isinstance(self._n, Exception):
            raise self._n
        return self._n


class _FakeFrame:
    def __init__(self, mapping):
        self._m = mapping

    def locator(self, selector):
        val = self._m.get(selector, 0)
        return _FakeLocator(val)


class _FakePage:
    """最小替身：frames 已包含主 frame，与真实 Playwright 行为一致。"""

    def __init__(self, frames):
        self.frames = frames


def _driver(page):
    from ai_tester.driver import PlaywrightDriver

    d = PlaywrightDriver.__new__(PlaywrightDriver)
    d.page = page
    return d


def test_counts_across_main_and_child_frames_without_double_counting():
    page = _FakePage([
        _FakeFrame({"#unique": 1, ".item": 3}),
        _FakeFrame({".item": 1}),
    ])

    d = _driver(page)

    # 主 frame 只算一次：#unique 为 1 而不是 2
    assert d.count_matches("#unique") == 1
    # 跨 frame 累加：3 + 1
    assert d.count_matches(".item") == 4


def test_returns_zero_when_nothing_matches():
    d = _driver(_FakePage([_FakeFrame({})]))
    assert d.count_matches("#nope") == 0


def test_returns_none_for_empty_selector():
    d = _driver(_FakePage([_FakeFrame({})]))
    assert d.count_matches("") is None
    assert d.count_matches("   ") is None
    assert d.count_matches(None) is None


def test_a_broken_frame_does_not_abort_the_count():
    """某个 frame 里 selector 语法不成立时跳过它，其它 frame 仍计数。"""
    page = _FakePage([
        _FakeFrame({"#x": 1}),
        _FakeFrame({"#x": ValueError("bad selector")}),
    ])
    d = _driver(page)
    assert d.count_matches("#x") == 1
