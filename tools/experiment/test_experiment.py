"""实验靶场与用例生成的冒烟测试。

这些测试保证实验本身是可复现的：
- 靶场三个变体的关键差异（id 是否存在、按钮标签）
- 注入的 bug 真的会让“保存”失效
- 三组用例定义结构正确（B 组 selector 全空，C 组用录制 selector）

不调用任何大模型，不消耗 token。
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.experiment.cases import build_a_script, build_b_case, build_c_case  # noqa: E402
from tools.experiment.serve import start  # noqa: E402


@pytest.fixture(scope="module")
def site():
    srv, port, _ = start(0)
    yield f"http://127.0.0.1:{port}"
    srv.shutdown()


@pytest.fixture(scope="module")
def browser():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        yield b
        b.close()


def _login_to_list(page, url):
    page.goto(url)
    page.fill("[data-role='username']", "u")
    page.fill("[data-role='password']", "p")
    page.locator("[data-role='login']").click()
    return page.locator("[data-role='view']")


def test_variants_differ_in_the_way_the_experiment_needs(site, browser):
    """三种变体必须让 selector 的可用性不同，否则实验没有意义。"""
    page = browser.new_page()

    page.goto(site + "/")
    assert page.locator("#login").count() == 1
    assert page.locator("[data-role='login']").evaluate("e => e.tagName") == "BUTTON"

    page.goto(site + "/?variant=mild")
    assert page.locator("#login").count() == 0, "温和改版应改掉 id"
    assert page.locator("#btn-submit").count() == 1
    assert page.locator("[data-role='login']").evaluate("e => e.tagName") == "BUTTON"
    assert page.locator("[data-role='login']").inner_text() == "立即登录"

    page.goto(site + "/?variant=aggressive")
    assert page.locator("#login").count() == 0
    assert page.locator("[data-role='login']").evaluate("e => e.tagName") == "DIV"

    page.close()


def test_full_flow_works_in_every_variant(site, browser):
    """页面本身在任何变体下都必须能被人正常走完 —— 否则测的就不是“改版”而是“坏了”。"""
    for suffix in ("", "?variant=mild", "?variant=aggressive"):
        page = browser.new_page()
        views = _login_to_list(page, site + "/" + suffix)
        assert views.count() == 5, suffix
        views.first.click()
        page.fill("[data-role='emp-name']", "张三")
        page.locator("[data-role='save']").click()
        assert "已保存" in page.inner_text(".msg"), suffix
        page.close()


def test_injected_bug_makes_save_silently_fail(site, browser):
    """误报测试的前提：注入的缺陷真的不报保存成功，但页面也不崩。"""
    page = browser.new_page()
    views = _login_to_list(page, site + "/?bug=save-noop")
    views.first.click()
    page.fill("[data-role='emp-name']", "张三")
    page.locator("[data-role='save']").click()
    assert page.inner_text(".msg").strip() == ""
    page.close()


def test_b_group_has_no_selectors_and_c_group_has_recorded_ones():
    """B 组完全依赖意图；C 组保留录制 selector，只有断言步骤为空。"""
    b = build_b_case("b")
    c = build_c_case("c")

    assert all(not (s.get("selector") or "").strip() for s in b["steps"])
    assert any((s.get("selector") or "").strip() for s in c["steps"])
    # 两组业务路径一致
    assert len(b["steps"]) == len(c["steps"])


def test_a_group_script_is_valid_python_naming_the_original_ids():
    src = build_a_script("http://example.test/")
    compile(src, "<a-group>", "exec")
    assert "#username" in src and "#login" in src and "#save" in src
