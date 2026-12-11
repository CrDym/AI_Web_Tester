#!/usr/bin/env python3
"""对照实验的三组实现：同一业务路径，三种定位策略。

业务路径：登录 → 打开列表 → 编辑第一个员工 → 保存。

  A 组（纯 selector）  传统 Playwright 写法，靠 id/结构定位。
  B 组（纯 intent）    SOLO 用例，selector 全空，只写意图（运行时每次调 AI 定位）。
  C 组（混合）         录制式 selector + 失效时自愈。

本文件只负责“生成用例定义”，实际执行由 runner 完成：
- A 组直接交给 Playwright pytest 脚本执行（无需 SOLO）。
- B/C 组生成 SOLO 用例 JSON，通过控制台 API 导入后运行。

用法：
    python tools/experiment/cases.py --emit-a      # 打印 A 组 pytest 脚本
    python tools/experiment/cases.py --emit-bc     # 打印 B/C 组 SOLO 用例 JSON
"""
import argparse
import json
from typing import Any, Dict, List

# ---------------------------------------------------------------- 用例意图
# 三组共享同一份“人话描述”，保证业务路径完全一致。

STEPS = [
    ("输入用户名", "username"),
    ("输入密码", "password"),
    ("点击登录按钮", "login"),
    ("点击第一个员工的查看", "view"),
    ("修改姓名为张三", "emp-name"),
    ("点击保存按钮", "save"),
]


# ---------------------------------------------------------------- A 组：纯 selector
# 刻意使用 id 与结构选择器 —— 这正是“页面改版就会失效”的写法。
A_SELECTORS = {
    "username": "#username",
    "password": "#password",
    "login": "#login",
    "view": "#emp-table tbody tr:nth-child(1) a",
    "emp-name": "#emp-name",
    "save": "#save",
}


def build_a_script(base_url: str) -> str:
    """生成 A 组的 Playwright pytest 脚本（不依赖 SOLO 的引擎）。"""
    return f'''"""A 组：纯 selector。由 tools/experiment/cases.py 生成，勿手改。

这一组的价值是“基线”：它代表传统写法在页面改版后的脆弱程度。
"""
import os

import pytest
from playwright.sync_api import sync_playwright

BASE_URL = os.environ.get("EXP_BASE_URL", "{base_url}")


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        yield browser
        browser.close()


@pytest.fixture
def page(browser):
    ctx = browser.new_context()
    pg = ctx.new_page()
    yield pg
    ctx.close()


def test_login_and_edit_first_employee(page):
    page.goto(BASE_URL)

    page.fill("{A_SELECTORS['username']}", "tester")
    page.fill("{A_SELECTORS['password']}", "secret")
    page.click("{A_SELECTORS['login']}")

    page.click("{A_SELECTORS['view']}")
    page.fill("{A_SELECTORS['emp-name']}", "张三")
    page.click("{A_SELECTORS['save']}")

    assert "已保存" in page.inner_text(".msg")
'''


# ---------------------------------------------------------------- B 组：纯 intent
def build_b_case(name: str) -> Dict[str, Any]:
    """B 组：selector 全部为空，只给意图。运行时靠 AI 定位每个元素。"""
    intents = [
        "在用户名输入框填写 tester",
        "在密码输入框填写 secret",
        "点击登录按钮",
        "在员工列表中点击第一行的『查看』",
        "把姓名输入框的内容改成张三",
        "点击保存按钮",
    ]
    types = ["input", "input", "click", "click", "input", "click"]
    values = ["tester", "secret", "", "", "张三", ""]
    steps: List[Dict[str, Any]] = []
    for t, intent, value in zip(types, intents, values):
        step: Dict[str, Any] = {"type": t, "selector": "", "intent": intent}
        if value:
            step["value"] = value
        steps.append(step)
    steps.append({"type": "assert", "assert_type": "text", "value": "已保存", "intent": "断言出现已保存提示"})
    return {"name": name, "start_url": "{{EXP_BASE_URL}}", "steps": steps}


# ---------------------------------------------------------------- C 组：混合
def build_c_case(name: str) -> Dict[str, Any]:
    """C 组：录制式 selector；页面改版导致失效时由自愈接管。"""
    return {
        "name": name,
        "start_url": "{{EXP_BASE_URL}}",
        "steps": [
            {"type": "input", "selector": A_SELECTORS["username"], "value": "tester", "intent": "在用户名输入框填写 tester"},
            {"type": "input", "selector": A_SELECTORS["password"], "value": "secret", "intent": "在密码输入框填写 secret"},
            {"type": "click", "selector": A_SELECTORS["login"], "intent": "点击登录按钮"},
            {"type": "click", "selector": A_SELECTORS["view"], "intent": "在员工列表中点击第一行的『查看』"},
            {"type": "input", "selector": A_SELECTORS["emp-name"], "value": "张三", "intent": "把姓名输入框的内容改成张三"},
            {"type": "click", "selector": A_SELECTORS["save"], "intent": "点击保存按钮"},
            {"type": "assert", "assert_type": "text", "value": "已保存", "intent": "断言出现已保存提示"},
        ],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="生成对照实验用例")
    ap.add_argument("--emit-a", action="store_true", help="输出 A 组 pytest 脚本")
    ap.add_argument("--emit-bc", action="store_true", help="输出 B/C 组 SOLO 用例 JSON")
    ap.add_argument("--base-url", default="http://127.0.0.1:8899/", help="靶场地址")
    args = ap.parse_args()

    if args.emit_a:
        print(build_a_script(args.base_url))
        return 0
    if args.emit_bc:
        print(json.dumps([build_b_case("实验-B组-纯意图"), build_c_case("实验-C组-混合")], ensure_ascii=False, indent=2))
        return 0
    ap.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
