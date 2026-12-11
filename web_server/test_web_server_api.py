import importlib
import json
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def app_client(tmp_path, monkeypatch):
    project_root = Path(__file__).resolve().parents[1]
    web_root = project_root / "web_server"
    monkeypatch.setenv("AI_TESTER_DB_PATH", str(tmp_path / "tester.db"))
    monkeypatch.syspath_prepend(str(project_root))
    monkeypatch.syspath_prepend(str(web_root))

    for name in ["web_server.app", "web_server.database", "app", "database"]:
        sys.modules.pop(name, None)

    app_module = importlib.import_module("web_server.app")
    app_module.CASES_DIR = str(tmp_path / "recorded_cases")
    app_module.SCRIPTS_DIR = str(tmp_path / "recorded_scripts")
    app_module.RUNS_DIR = str(tmp_path / "run_history")
    app_module.SUITES_DIR = str(tmp_path / "suites")
    app_module.SUITE_RUNS_DIR = str(tmp_path / "suite_history")
    app_module.ENVS_FILE = str(tmp_path / "environments.json")
    app_module.PROMPTS_DIR = str(tmp_path / "prompts")
    os.makedirs(app_module.CASES_DIR, exist_ok=True)
    os.makedirs(app_module.SCRIPTS_DIR, exist_ok=True)
    os.makedirs(app_module.RUNS_DIR, exist_ok=True)
    os.makedirs(app_module.PROMPTS_DIR, exist_ok=True)

    env_path = tmp_path / ".env"
    env_path.write_text(
        "OPENAI_API_BASE=https://example.test/v1\n"
        "OPENAI_API_KEY=sk-test-secret-value\n"
        "OPENAI_MODEL_NAME=gpt-test\n",
        encoding="utf-8",
    )
    app_module.PROJECT_ROOT = str(tmp_path)

    token = "test-token"
    app_module.active_tokens[token] = {"username": "tester", "exp": app_module._now_ts() + 3600}
    client = TestClient(app_module.app)
    return app_module, client, {"Authorization": f"Bearer {token}"}


def _create_case(client, headers, **overrides):
    payload = {
        "name": "case",
        "start_url": "https://example.test",
        "steps": [{"type": "click", "selector": "#old", "intent": "点击按钮"}],
        "tags": [],
        "variables": {},
        "dataset": [],
    }
    payload.update(overrides)
    res = client.post("/api/cases", headers=headers, json=payload)
    assert res.status_code == 200, res.text
    return res.json()["id"]


def test_upload_script_rejects_path_traversal(app_client):
    _, client, headers = app_client

    res = client.post(
        "/api/upload_script",
        headers=headers,
        json={"name": "../bad.py", "script": "print('bad')"},
    )

    assert res.status_code == 400


def test_prompt_update_rejects_invalid_filename(app_client):
    _, client, headers = app_client

    res = client.put("/api/prompts/bad.py", headers=headers, json={"content": "x"})

    assert res.status_code == 400


def test_config_masks_key_and_blank_save_preserves_existing_key(app_client, tmp_path):
    _, client, headers = app_client

    res = client.get("/api/config", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["OPENAI_API_KEY_SET"] is True
    assert data["OPENAI_API_KEY"] != "sk-test-secret-value"
    assert "..." in data["OPENAI_API_KEY"]

    res = client.post(
        "/api/config",
        headers=headers,
        json={"OPENAI_API_BASE": "https://changed.test/v1", "OPENAI_MODEL_NAME": "gpt-next"},
    )
    assert res.status_code == 200
    env_text = (tmp_path / ".env").read_text(encoding="utf-8")
    assert "OPENAI_API_KEY=sk-test-secret-value" in env_text
    assert "OPENAI_MODEL_NAME=gpt-next" in env_text


def test_config_save_preserves_unknown_env_keys(app_client, tmp_path):
    _, client, headers = app_client
    env_path = tmp_path / ".env"
    env_path.write_text(
        "# keep me\n"
        "OPENAI_API_BASE=https://example.test/v1\n"
        "CUSTOM_SETTING=still-here\n"
        "OPENAI_API_KEY=sk-test-secret-value\n"
        "OPENAI_MODEL_NAME=gpt-test\n",
        encoding="utf-8",
    )

    res = client.post(
        "/api/config",
        headers=headers,
        json={"OPENAI_API_BASE": "https://changed.test/v1"},
    )

    assert res.status_code == 200
    env_text = env_path.read_text(encoding="utf-8")
    assert "# keep me" in env_text
    assert "CUSTOM_SETTING=still-here" in env_text
    assert "OPENAI_API_BASE=https://changed.test/v1" in env_text
    assert "OPENAI_API_KEY=sk-test-secret-value" in env_text


def test_config_test_uses_saved_key_when_request_key_blank(app_client, monkeypatch):
    _, client, headers = app_client
    import web_server.routes_config as routes_config
    seen = {}

    class FakeLLM:
        def __init__(self, **kwargs):
            seen.update(kwargs)

        def invoke(self, _messages):
            class Resp:
                content = "pong"
                response_metadata = {}

            return Resp()

    monkeypatch.setattr(routes_config, "create_chat_openai", lambda **kwargs: FakeLLM(**kwargs))

    res = client.post(
        "/api/config/test",
        headers=headers,
        json={
            "OPENAI_API_BASE": "https://changed.test/v1",
            "OPENAI_API_KEY": "",
            "OPENAI_MODEL_NAME": "gpt-next",
        },
    )

    assert res.status_code == 200, res.text
    assert res.json()["status"] == "success"
    assert seen["api_key"] == "sk-test-secret-value"
    assert seen["base_url"] == "https://changed.test/v1"
    assert seen["model"] == "gpt-next"


def test_compat_chat_openai_accepts_string_response():
    from src.ai_tester.llm_utils import CompatChatOpenAI

    llm = CompatChatOpenAI(model="gpt-test", api_key="sk-test", base_url="https://example.test/v1")
    result = llm._create_chat_result("pong")

    assert result.generations[0].message.content == "pong"


def test_prompt_update_creates_backup(app_client):
    app_module, client, headers = app_client
    prompt_path = Path(app_module.PROMPTS_DIR) / "demo.txt"
    prompt_path.write_text("old prompt", encoding="utf-8")

    res = client.put("/api/prompts/demo.txt", headers=headers, json={"content": "new prompt"})

    assert res.status_code == 200, res.text
    assert prompt_path.read_text(encoding="utf-8") == "new prompt"
    backup_name = res.json()["backup"]
    assert backup_name and backup_name.startswith("demo.txt.") and backup_name.endswith(".bak")
    assert (Path(app_module.PROMPTS_DIR) / backup_name).read_text(encoding="utf-8") == "old prompt"


def test_recorder_cases_requires_token_when_configured(app_client, monkeypatch):
    _, client, headers = app_client
    monkeypatch.setenv("AI_TESTER_RECORDER_TOKEN", "recorder-secret")

    payload = {
        "name": "recorded",
        "start_url": "https://example.test",
        "steps": [{"type": "click", "selector": "#ok", "intent": "点击确认"}],
    }
    res = client.post("/api/recorder/cases", json=payload)
    assert res.status_code == 401

    res = client.post("/api/recorder/cases", headers={"X-Recorder-Token": "recorder-secret"}, json=payload)
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "success"


def test_stop_unknown_run_returns_404(app_client):
    _, client, headers = app_client

    res = client.post("/api/runs/nope/stop", headers=headers)

    assert res.status_code == 404


def test_case_partial_update_preserves_steps(app_client):
    _, client, headers = app_client
    case_id = _create_case(client, headers)

    res = client.put("/api/cases/%s" % case_id, headers=headers, json={"name": "renamed", "tags": ["smoke"]})
    assert res.status_code == 200, res.text

    res = client.get("/api/cases/%s" % case_id, headers=headers)
    assert res.status_code == 200
    doc = res.json()
    assert doc["name"] == "renamed"
    assert doc["tags"] == ["smoke"]
    assert doc["steps"] == [{"type": "click", "selector": "#old", "intent": "点击按钮"}]


def test_create_suite_rejects_missing_case_reference(app_client):
    _, client, headers = app_client

    res = client.post("/api/suites", headers=headers, json={"name": "bad suite", "case_ids": ["missing.json"]})

    assert res.status_code == 400
    assert res.json()["missing_case_ids"] == ["missing.json"]


def test_delete_case_removes_suite_references(app_client):
    _, client, headers = app_client
    case_id = _create_case(client, headers)
    other_id = _create_case(client, headers, name="other")
    res = client.post("/api/suites", headers=headers, json={"name": "suite", "setup_case_id": case_id, "case_ids": [other_id, case_id]})
    assert res.status_code == 200, res.text
    suite_id = res.json()["id"]

    res = client.delete("/api/cases/%s" % case_id, headers=headers)
    assert res.status_code == 200, res.text
    assert res.json()["affected_suites"] == 1

    res = client.get("/api/suites/%s" % suite_id, headers=headers)
    assert res.status_code == 200
    suite = res.json()
    assert suite["setup_case_id"] is None
    assert suite["case_ids"] == [other_id]


def test_run_suite_rejects_missing_case_reference(app_client):
    app_module, client, headers = app_client
    now = app_module._now_ts()
    db = app_module.SessionLocal()
    try:
        db.add(app_module.SuiteModel(
            id="suite_missing",
            name="missing suite",
            case_ids='["missing.json"]',
            created_at=now,
            updated_at=now,
        ))
        db.commit()
    finally:
        db.close()

    res = client.post("/api/suites/suite_missing/run", headers=headers)

    assert res.status_code == 400
    assert res.json()["missing_case_ids"] == ["missing.json"]


def test_basic_authenticated_case_suite_flow(app_client):
    _, client, headers = app_client
    case_id = _create_case(client, headers, name="flow case")

    res = client.get("/api/cases", headers=headers)
    assert res.status_code == 200
    assert any(item["id"] == case_id for item in res.json())

    res = client.post("/api/suites", headers=headers, json={"name": "flow suite", "case_ids": [case_id]})
    assert res.status_code == 200, res.text
    suite_id = res.json()["id"]

    res = client.get("/api/suites/%s" % suite_id, headers=headers)
    assert res.status_code == 200
    assert res.json()["case_ids"] == [case_id]

    res = client.delete("/api/cases/%s" % case_id, headers=headers)
    assert res.status_code == 200

    res = client.get("/api/suites/%s" % suite_id, headers=headers)
    assert res.status_code == 200
    assert res.json()["case_ids"] == []


def test_heal_approve_updates_old_selector(app_client):
    _, client, headers = app_client
    case_id = _create_case(client, headers)

    res = client.post(
        "/api/cases/%s/heal/approve" % case_id,
        headers=headers,
        json={"old_selector": "#old", "new_selector": "[data-testid='new']"},
    )
    assert res.status_code == 200, res.text

    res = client.get("/api/cases/%s" % case_id, headers=headers)
    steps = res.json()["steps"]
    assert steps[0]["selector"] == "[data-testid='new']"


def test_heal_approve_empty_selector_by_intent(app_client):
    _, client, headers = app_client
    case_id = _create_case(
        client,
        headers,
        steps=[{"type": "click", "selector": "", "intent": "点击保存"}],
    )

    res = client.post(
        "/api/cases/%s/heal/approve" % case_id,
        headers=headers,
        json={"old_selector": "", "new_selector": "#save", "step_intent": "点击保存"},
    )
    assert res.status_code == 200, res.text

    res = client.get("/api/cases/%s" % case_id, headers=headers)
    assert res.json()["steps"][0]["selector"] == "#save"


def test_heal_approve_rejects_ambiguous_empty_selector_intent(app_client):
    _, client, headers = app_client
    case_id = _create_case(
        client,
        headers,
        steps=[
            {"type": "click", "selector": "", "intent": "点击保存"},
            {"type": "click", "selector": "", "intent": "点击保存"},
        ],
    )

    res = client.post(
        "/api/cases/%s/heal/approve" % case_id,
        headers=headers,
        json={"old_selector": "", "new_selector": "#save", "step_intent": "点击保存"},
    )

    assert res.status_code == 409
    assert res.json()["error"] == "Multiple matching steps found for intent"


def test_build_python_script_assert_never_self_heals_and_no_content_fallback(app_client):
    app_module, _, _ = app_client

    case = {
        "name": "assert case",
        "start_url": "https://example.test",
        "steps": [
            {"type": "assert", "assert_type": "text", "value": "成功", "selector": "", "intent": "断言成功"},
            {"type": "assert", "assert_type": "url", "value": "/done", "selector": "", "intent": "断言 URL"},
            {"type": "assert", "assert_type": "visible", "selector": "#x", "intent": "断言可见"},
        ],
        "variables": {},
        "dataset": [],
    }
    script = app_module._build_python_script(case)

    # 不再走 HTML 源码兜底
    assert "page.content()" not in script
    # 断言步骤永不进入自愈
    assert "healer.heal" not in script
    # 文本断言使用 .first + count + wait_for(visible) 语义可见断言
    assert ".first" in script
    assert "AssertionError" in script
    # 生成的脚本可编译
    compile(script, "<gen>", "exec")


def test_build_python_script_intent_injection_compiles(app_client):
    app_module, _, _ = app_client

    malicious_intent = "验证{__import__('os').getpid()}\nnewline'quote\""
    case = {
        "name": "inject case",
        "start_url": "https://example.test",
        "steps": [
            {"type": "click", "selector": "#a", "intent": malicious_intent, "value": ""},
        ],
        "variables": {},
        "dataset": [],
    }
    script = app_module._build_python_script(case)

    # intent 必须只出现在字符串字面量里（repr 转义），不能进入 f-string 花括号外的裸文本
    # 关键安全保证：脚本可编译且 intent 文本被 repr 当作纯数据
    assert "step_intent_display_0" in script
    # display_intent 不再被字面拼接到 print 的 f-string 模板里
    assert "(意图: {display_intent})" not in script
    assert "(意图: {" not in script  # 防止把 intent 直接插入字面文本
    # 必须可编译（注入不能造成 SyntaxError 或代码执行）
    compile(script, "<gen>", "exec")


def test_build_python_script_dataset_true_none_compiles(app_client):
    app_module, _, _ = app_client

    case = {
        "name": "dataset case",
        "start_url": "https://example.test",
        "steps": [{"type": "click", "selector": "#a", "intent": "点击"}],
        "variables": {},
        "dataset": [{"flag": True, "empty": None, "name": "中文"}],
    }
    script = app_module._build_python_script(case)

    # repr 产生 Python 合法字面量 True/None
    assert "True" in script
    assert "None" in script
    assert "true" not in script.replace("True", "").replace("wait_for", "")
    # 可编译
    compile(script, "<gen>", "exec")


def test_build_python_script_does_not_require_openai_key(app_client, monkeypatch):
    """回归：无 OPENAI_API_KEY 环境下，生成的回放脚本可真实执行纯 selector 步骤且不构造 AI。

    产品阻塞点修复：原 `_build_python_script` 无条件生成 `agent = AITesterAgent(...)`，
    其构造 (ChatOpenAI) 校验 OPENAI_API_KEY 非空，导致纯 selector 回放在 page.goto 之前
    即因 pydantic ValidationError 而失败。修复后 agent/healer 与 OPENAI_API_KEY 同条件构造，
    纯回放路径不依赖 AI 凭据；仅当真正触发自愈时才需要 AI（此时若未配置则明确失败，不吞错）。

    本测试行为级：monkeypatch 删除 OPENAI_API_KEY，exec 生成脚本，用桩 page/driver 实际调用
    生成的 test_recorded_flow，断言确定性步骤被执行且 AITesterAgent 从未被构造。
    隔离存储、不读项目 .env、不伪造凭据。
    """
    app_module, _, _ = app_client
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    case = {
        "name": "replay no-ai",
        "start_url": "https://example.test",
        "steps": [
            {"type": "click", "selector": "#btn1", "intent": "点击登录", "value": ""},
            {"type": "input", "selector": "#acc", "intent": "输入账号 admin", "value": "admin"},
        ],
        "variables": {},
        "dataset": [],
    }
    script = app_module._build_python_script(case)

    # 桩 ai_tester：记录 perform_action 调用，并跟踪 AITesterAgent 是否被构造
    performed = []
    ai_constructed = {"count": 0}

    class _StubDriver:
        def __init__(self, page):
            self.page = page

        def perform_action(self, action, target_id, value=None):
            performed.append((action, target_id, value))

        def get_screenshot(self, *a, **k):
            return ""

        def switch_to_latest_page(self):
            return self.page

        def _get_locator(self, selector):
            return self.page.locator(selector)

    class _StubAITesterAgent:
        def __init__(self, *a, **k):
            ai_constructed["count"] += 1
            raise AssertionError("AITesterAgent must not be constructed without OPENAI_API_KEY")

        def get_dom_tree_str(self):
            return ""

    class _StubSelfHealer:
        def __init__(self, *a, **k):
            raise AssertionError("SelfHealer must not be constructed without OPENAI_API_KEY")

    # 桩 pytest / dotenv / page，注入到 exec 的 globals
    class _StubPage:
        def __init__(self):
            self.gotos = []
            self.timeouts = []

        def goto(self, url, **k):
            self.gotos.append(url)

        def wait_for_timeout(self, ms):
            self.timeouts.append(ms)

        def locator(self, selector):
            class _L:
                def count(self_):
                    return 1

                def wait_for(self_, **k):
                    pass

                def first(self_):
                    return self_

            return _L()

    import types as _types
    ai_stub = _types.ModuleType("ai_tester")
    ai_stub.PlaywrightDriver = _StubDriver
    ai_stub.AITesterAgent = _StubAITesterAgent
    ai_stub.SelfHealer = _StubSelfHealer
    ai_stub.__all__ = ["PlaywrightDriver", "AITesterAgent", "SelfHealer"]

    pytest_stub = _types.ModuleType("pytest")
    def _parametrize(*a, **k):
        def deco(fn):
            return fn
        return deco
    pytest_stub.mark = _types.SimpleNamespace(parametrize=_parametrize)

    dotenv_stub = _types.ModuleType("dotenv")
    dotenv_stub.load_dotenv = lambda *a, **k: False

    # 注册到 sys.modules，使生成脚本中的 `from ai_tester import ...` 解析到桩而非真实包
    saved_ai = sys.modules.get("ai_tester")
    saved_pytest = sys.modules.get("pytest")
    saved_dotenv = sys.modules.get("dotenv")
    sys.modules["ai_tester"] = ai_stub
    sys.modules["pytest"] = pytest_stub
    sys.modules["dotenv"] = dotenv_stub
    try:
        sandbox_globals = {
            "__name__": "gen_replay_no_ai",
            "ai_tester": ai_stub,
            "pytest": pytest_stub,
            "dotenv": dotenv_stub,
        }
        # exec 生成的脚本（模块级定义 dataset + test_recorded_flow）
        exec(compile(script, "<gen>", "exec"), sandbox_globals)
        test_fn = sandbox_globals["test_recorded_flow"]
    finally:
        for name, prev in (("ai_tester", saved_ai), ("pytest", saved_pytest), ("dotenv", saved_dotenv)):
            if prev is not None:
                sys.modules[name] = prev
            else:
                sys.modules.pop(name, None)

    # 实际调用生成的测试函数：传入桩 page 与 dataset 中第一行（这里为空 dict 合并 runtime_vars）
    page = _StubPage()
    dataset = sandbox_globals["dataset"]
    assert dataset, "dataset should have at least one row"
    test_fn(page, dataset[0])

    # —— 断言：确定性步骤被执行，AI 从未构造 ——
    assert ai_constructed["count"] == 0, "AITesterAgent was constructed without OPENAI_API_KEY"
    # 起始页被访问
    assert page.gotos == ["https://example.test"], f"unexpected gotos: {page.gotos}"
    # click + input 两个确定性步骤均通过 perform_action 回放
    assert performed == [
        ("click", "SELECTOR:#btn1", ""),
        ("type", "SELECTOR:#acc", "admin"),
    ], f"unexpected performed actions: {performed}"


def test_backup_restore_preserves_variables_and_group(app_client):
    """备份恢复完整性：恢复后 steps 与 variables 都应回到备份版本。"""
    app_module, client, headers = app_client

    # 1. 创建含 variables、group、steps 的用例
    case_id = _create_case(
        client,
        headers,
        name="restore_integrity",
        variables={"account": "a", "token": "t1"},
        steps=[{"type": "click", "selector": "#old", "intent": "点击"}],
        group_name="g1",
    )

    # 2. 修改 steps + variables（触发备份写入当前版本，再更新为新版本）
    res = client.put(
        f"/api/cases/{case_id}",
        headers=headers,
        json={
            "start_url": "https://example.test",
            "steps": [{"type": "input", "selector": "#new", "intent": "输入", "value": "x"}],
            "variables": {"account": "b", "token": "t2"},
            "dataset": [],
            "group_name": "g2",
        },
    )
    assert res.status_code == 200, res.text

    # 3. restore → 应回到第一个备份版本（创建时 + 第一次更新前写入的备份）
    res = client.post(f"/api/cases/{case_id}/restore", headers=headers)
    assert res.status_code == 200, res.text

    # 4. 重新读取，断言 steps 与 variables 都已恢复
    res = client.get(f"/api/cases/{case_id}", headers=headers)
    assert res.status_code == 200, res.text
    case = res.json()
    assert case["steps"] == [{"type": "click", "selector": "#old", "intent": "点击"}]
    assert case["variables"] == {"account": "a", "token": "t1"}


def test_get_cases_without_auth_returns_401(app_client):
    """鉴权拒绝路径：不带 Authorization 头请求 GET /api/cases 应返回 401。"""
    _, client, _ = app_client
    res = client.get("/api/cases")
    assert res.status_code == 401


def test_cleanup_runs_keeps_recent_and_trashes_rest(app_client):
    app_module, client, headers = app_client
    # 造 3 条终态运行目录：2 旧 1 新（started_at 间隔拉大，避免文件系统 mtime 粒度影响）
    def make_run(rid, ts, status):
        d = Path(app_module.RUNS_DIR) / rid
        d.mkdir(parents=True, exist_ok=True)
        (d / "meta.json").write_text(json.dumps({
            "id": rid, "case_id": "c1", "status": status,
            "started_at": ts, "ended_at": ts,
        }), encoding="utf-8")
    base = 1_700_000_000
    make_run("run_old_1", base - 3600, "completed")
    make_run("run_old_2", base - 3500, "completed")
    # pending 运行不应参与清理
    make_run("run_pending1", base - 150, "running")
    make_run("run_new_1", base, "completed")
    res = client.post("/api/runs/cleanup", json={"keep": 1}, headers=headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert sorted(body["trashed"]) == ["run_old_1", "run_old_2"], body
    # 保留的新目录仍在
    assert (Path(app_module.RUNS_DIR) / "run_new_1").exists()
    # pending 目录不被清理
    assert (Path(app_module.RUNS_DIR) / "run_pending1").exists()
    # 三方都在回收区
    deleted = list((Path(app_module.RUNS_DIR) / "_deleted").iterdir())
    assert len(deleted) == 2
    # 无 token 不可用
    res2 = client.post("/api/runs/cleanup", json={"keep": 5})
    assert res2.status_code == 401


def test_migrate_run_meta_adds_log_ts_for_legacy_logs(app_client, tmp_path):
    """旧 meta 只有 logs：补齐等长的 log_ts 零值，并因 changed=True 重写文件。"""
    app_module, _, _ = app_client
    meta_path = tmp_path / "legacy_meta.json"
    meta_path.write_text(
        json.dumps({"id": "run_legacy", "logs": ["a", "b", "c"]}),
        encoding="utf-8",
    )
    meta = json.loads(meta_path.read_text(encoding="utf-8"))

    migrated = app_module._migrate_run_meta(meta, str(meta_path))

    assert migrated["logs"] == ["a", "b", "c"]
    assert migrated["log_ts"] == [0, 0, 0]
    on_disk = json.loads(meta_path.read_text(encoding="utf-8"))
    assert on_disk["log_ts"] == [0, 0, 0]


def test_migrate_run_meta_aligns_log_ts_length(app_client):
    """log_ts 比 logs 短则补零，比 logs 长则截断到相同长度。"""
    app_module, _, _ = app_client

    shorter = app_module._migrate_run_meta({"logs": ["a", "b", "c"], "log_ts": [10]})
    assert shorter["logs"] == ["a", "b", "c"]
    assert shorter["log_ts"] == [10, 0, 0]

    longer = app_module._migrate_run_meta({"logs": ["a", "b"], "log_ts": [10, 20, 30, 40]})
    assert longer["logs"] == ["a", "b"]
    assert longer["log_ts"] == [10, 20]


def test_migrate_run_meta_empty_meta_keeps_both_lists_empty(app_client):
    """空 meta 迁移后 logs 与 log_ts 都是空列表。"""
    app_module, _, _ = app_client

    migrated = app_module._migrate_run_meta({})

    assert migrated["logs"] == []
    assert migrated["log_ts"] == []


def test_nl2case_route_returns_503_when_prompt_missing(app_client):
    """NL2Case 在提示词目录为空时返回 503，并在错误信息中带上文件名。"""
    app_module, client, headers = app_client

    res = client.post(
        "/api/cases/generate",
        headers=headers,
        json={"name": "nl", "start_url": "https://example.test", "instruction": "点击登录"},
    )

    assert res.status_code == 503, res.text
    assert "nl2case_system_prompt.txt" in res.text
    assert list(Path(app_module.PROMPTS_DIR).iterdir()) == []


def test_nl_import_preview_returns_503_when_prompt_missing(app_client):
    """NL 导入预览在提示词目录为空时返回 503，并在错误信息中带上文件名。"""
    app_module, client, headers = app_client

    res = client.post(
        "/api/cases/import_nl/preview",
        headers=headers,
        json={"text": "打开首页，点击登录"},
    )

    assert res.status_code == 503, res.text
    assert "nl_import_system_prompt.txt" in res.text
    assert list(Path(app_module.PROMPTS_DIR).iterdir()) == []


def test_ai_fix_suggestion_reads_system_prompt_from_file(app_client, monkeypatch):
    """AI 修复建议的 system 提示词来自提示词文件，而不是旧的内联文本。"""
    app_module, _, _ = app_client
    seen = {}
    prompt_text = "这是测试用的 AI 修复提示词。"

    class FakeLLM:
        def __init__(self, **kwargs):
            seen["kwargs"] = kwargs

        def invoke(self, messages):
            seen["messages"] = messages

            class Resp:
                content = json.dumps({"root_cause": "r", "explanation": "e", "suggestions": ["s"]})
                response_metadata = {}

            return Resp()

    monkeypatch.setattr(app_module, "create_chat_openai", lambda **kwargs: FakeLLM(**kwargs))
    (Path(app_module.PROMPTS_DIR) / "ai_fix_system_prompt.txt").write_text(prompt_text, encoding="utf-8")

    suggestion = app_module._make_ai_fix_suggestion(
        {"id": "run_1", "case_id": "case_1", "status": "failed", "logs": ["boom"]},
        {"steps": [{"type": "click", "selector": "#a", "intent": "点击"}]},
    )

    assert suggestion["root_cause"] == "r"
    system_messages = [m for m in seen["messages"] if m.__class__.__name__ == "SystemMessage"]
    assert len(system_messages) == 1
    assert system_messages[0].content == prompt_text
    assert "资深自动化测试工程师" not in system_messages[0].content


def test_ai_fix_suggestion_fails_when_prompt_missing(app_client, monkeypatch):
    """AI 修复提示词文件缺失时抛出带文件名的错误，而不是静默降级。"""
    app_module, _, _ = app_client
    monkeypatch.setattr(app_module, "create_chat_openai", lambda **kwargs: pytest.fail("不应调用模型"))

    with pytest.raises(Exception) as exc_info:
        app_module._make_ai_fix_suggestion({"id": "run_1", "logs": []}, {"steps": []})

    assert "ai_fix_system_prompt.txt" in str(exc_info.value)


def test_get_prompts_dir_defaults_to_repo_prompts(monkeypatch):
    """未设置 AI_TESTER_PROMPTS_DIR 时返回仓库内 src/ai_tester/prompts 的绝对路径。"""
    from src.ai_tester.llm_utils import get_prompts_dir

    monkeypatch.delenv("AI_TESTER_PROMPTS_DIR", raising=False)
    repo_root = Path(__file__).resolve().parents[1]

    result = get_prompts_dir()

    assert os.path.isabs(result)
    assert Path(result) == repo_root / "src" / "ai_tester" / "prompts"


def test_get_prompts_dir_returns_absolute_for_set_variable(monkeypatch, tmp_path):
    """设置了 AI_TESTER_PROMPTS_DIR（绝对路径）时原样返回绝对路径。"""
    from src.ai_tester.llm_utils import get_prompts_dir

    target = tmp_path / "custom_prompts"
    target.mkdir()
    monkeypatch.setenv("AI_TESTER_PROMPTS_DIR", str(target))

    result = get_prompts_dir()

    assert os.path.isabs(result)
    assert Path(result) == target


def test_get_prompts_dir_resolves_relative_to_cwd(monkeypatch, tmp_path):
    """相对路径的 AI_TESTER_PROMPTS_DIR 以当前工作目录为基准解析。"""
    from src.ai_tester.llm_utils import get_prompts_dir

    workdir = tmp_path / "work"
    (workdir / "relative_prompts").mkdir(parents=True)
    monkeypatch.chdir(workdir)
    monkeypatch.setenv("AI_TESTER_PROMPTS_DIR", "relative_prompts")

    result = get_prompts_dir()

    assert os.path.isabs(result)
    assert Path(result) == (workdir / "relative_prompts").resolve()


def test_healer_loads_prompt_from_configured_prompts_dir(monkeypatch, tmp_path):
    """SelfHealer 从 AI_TESTER_PROMPTS_DIR 指向的目录读取 healer_system_prompt.txt。"""
    import src.ai_tester.healer as healer_module

    prompts_dir = tmp_path / "prompts"
    prompts_dir.mkdir()
    (prompts_dir / "healer_system_prompt.txt").write_text("测试用自愈提示词", encoding="utf-8")
    monkeypatch.setenv("AI_TESTER_PROMPTS_DIR", str(prompts_dir))
    monkeypatch.setenv("OPENAI_MODEL_NAME", "gpt-test")
    monkeypatch.setattr(healer_module, "create_chat_openai", lambda **kwargs: object())

    healer = healer_module.SelfHealer(cache_dir=str(tmp_path / "healer_cache"))

    assert healer.system_prompt == "测试用自愈提示词"


def test_extract_token_usage_reads_new_usage_metadata():
    from langchain_core.messages import AIMessage
    from src.ai_tester.llm_utils import extract_token_usage

    message = AIMessage(
        content="x",
        usage_metadata={"input_tokens": 11, "output_tokens": 7, "total_tokens": 18},
    )

    assert extract_token_usage(message) == {
        "prompt_tokens": 11,
        "completion_tokens": 7,
        "total_tokens": 18,
    }


def test_extract_token_usage_falls_back_to_legacy_response_metadata():
    from langchain_core.messages import AIMessage
    from src.ai_tester.llm_utils import extract_token_usage

    message = AIMessage(
        content="x",
        response_metadata={
            "token_usage": {"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7}
        },
    )

    assert extract_token_usage(message) == {
        "prompt_tokens": 3,
        "completion_tokens": 4,
        "total_tokens": 7,
    }


def test_extract_token_usage_returns_none_without_usage():
    from langchain_core.messages import AIMessage
    from src.ai_tester.llm_utils import extract_token_usage

    assert extract_token_usage(None) is None
    assert extract_token_usage(AIMessage(content="x")) is None


def test_extract_token_usage_tolerates_bad_values():
    from src.ai_tester.llm_utils import extract_token_usage

    class Fake:
        usage_metadata = {"input_tokens": "n/a", "output_tokens": None, "total_tokens": 5}
        response_metadata = {"token_usage": "not a dict"}

    # 数值无法解析、旧结构又不是 dict 时，返回 None 而不是抛异常
    assert extract_token_usage(Fake()) is None


def test_migrate_run_meta_backfills_passed_via_heal(app_client):
    """旧记录没有该字段时，按同样规则从 heal_events 回推。"""
    app_module, _client, _headers = app_client
    meta = {
        "status": "completed",
        "logs": [],
        "heal_events": [{"success": True}],
    }

    migrated = app_module._migrate_run_meta(meta)

    assert migrated["passed_via_heal"] is True


def test_migrate_run_meta_passed_via_heal_false_for_clean_or_failed(app_client):
    app_module, _client, _headers = app_client

    clean = app_module._migrate_run_meta({"status": "completed", "logs": [], "heal_events": []})
    assert clean["passed_via_heal"] is False

    failed = app_module._migrate_run_meta(
        {"status": "failed", "logs": ["boom"], "heal_events": [{"success": True}]}
    )
    assert failed["passed_via_heal"] is False


def test_runs_list_exposes_passed_via_heal(app_client, tmp_path):
    """历史列表带上该标记与自愈次数，列表即可提示“靠自愈通过”。"""
    app_module, client, headers = app_client

    run_id = "run_list_flag"
    run_dir = Path(app_module.RUNS_DIR) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "meta.json").write_text(
        json.dumps(
            {
                "id": run_id,
                "case_id": "case_x",
                "status": "completed",
                "started_at": 1,
                "logs": [],
                "heal_events": [{"success": True}],
                "passed_via_heal": True,
            }
        ),
        encoding="utf-8",
    )

    res = client.get("/api/runs", headers=headers)
    assert res.status_code == 200, res.text
    row = next(r for r in res.json() if r["id"] == run_id)
    assert row["passed_via_heal"] is True
    assert row["heal_count"] == 1


def test_get_environments_does_not_rewrite_a_normal_file(app_client):
    """GET 只读：内容已规范时不应改动文件（mtime 与内容都不变）。"""
    app_module, client, headers = app_client

    envs_file = Path(app_module.ENVS_FILE)
    envs_file.parent.mkdir(parents=True, exist_ok=True)
    payload = [{"id": "env_keep", "name": "测试环境", "base_url": "https://example.test"}]
    envs_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    import os
    import time
    os.utime(envs_file, (0, 0))  # 人为设一个旧时间戳
    before_mtime = envs_file.stat().st_mtime
    before_content = envs_file.read_text(encoding="utf-8")

    res = client.get("/api/environments", headers=headers)

    assert res.status_code == 200, res.text
    assert res.json() == payload
    assert envs_file.stat().st_mtime == before_mtime, "GET 不应改动文件"
    assert envs_file.read_text(encoding="utf-8") == before_content


def test_get_environments_still_normalises_when_needed(app_client):
    """内容不规范时仍会写回规范化结果（例如缺 id）。"""
    app_module, client, headers = app_client

    envs_file = Path(app_module.ENVS_FILE)
    envs_file.parent.mkdir(parents=True, exist_ok=True)
    envs_file.write_text(json.dumps([{"name": "无 id 环境", "base_url": "https://x.test"}]), encoding="utf-8")

    res = client.get("/api/environments", headers=headers)

    assert res.status_code == 200, res.text
    body = res.json()
    assert len(body) == 1 and body[0]["id"].startswith("env_")
    # 写回后文件也应带上 id
    assert json.loads(envs_file.read_text(encoding="utf-8"))[0]["id"] == body[0]["id"]


def test_heal_approve_rejects_non_unique_selector(app_client):
    """match_count 不是 1 时拒绝写回，并说明原因。"""
    _, client, headers = app_client
    case_id = _create_case(client, headers)

    res = client.post(
        "/api/cases/%s/heal/approve" % case_id,
        headers=headers,
        json={"old_selector": "#old", "new_selector": ".list-item", "match_count": 5},
    )

    assert res.status_code == 409, res.text
    body = res.json()
    assert body["match_count"] == 5
    assert "不是唯一" in body["error"]

    # 用例未被修改
    steps = client.get("/api/cases/%s" % case_id, headers=headers).json()["steps"]
    assert steps[0]["selector"] == "#old"


def test_heal_approve_accepts_unique_selector(app_client):
    """match_count == 1 时正常写回。"""
    _, client, headers = app_client
    case_id = _create_case(client, headers)

    res = client.post(
        "/api/cases/%s/heal/approve" % case_id,
        headers=headers,
        json={"old_selector": "#old", "new_selector": "[data-testid='new']", "match_count": 1},
    )

    assert res.status_code == 200, res.text
    steps = client.get("/api/cases/%s" % case_id, headers=headers).json()["steps"]
    assert steps[0]["selector"] == "[data-testid='new']"


def test_heal_approve_allows_when_uniqueness_unknown(app_client):
    """未提供 match_count（例如旧事件）时不阻断，保持向后兼容。"""
    _, client, headers = app_client
    case_id = _create_case(client, headers)

    res = client.post(
        "/api/cases/%s/heal/approve" % case_id,
        headers=headers,
        json={"old_selector": "#old", "new_selector": "[data-testid='new']"},
    )

    assert res.status_code == 200, res.text


def test_heal_event_stores_match_count(app_client):
    """引擎回传的 match_count 要写进 heal_events，供审计与批准校验使用。"""
    app_module, _client, _headers = app_client
    from web_server.app import active_runs

    run_id = "run_match_count"
    active_runs[run_id] = {"id": run_id, "status": "running", "screenshots": [], "heal_events": []}

    import asyncio
    from fastapi import Request

    payload = {
        "intent": "点击登录",
        "original_selector": "#old",
        "new_selector": ".ambiguous",
        "match_count": 3,
        "success": True,
    }

    class FakeRequest:
        async def json(self):
            return payload

    asyncio.run(app_module.push_heal_event(run_id, FakeRequest()))

    evt = active_runs[run_id]["heal_events"][0]
    assert evt["match_count"] == 3
    active_runs.pop(run_id, None)
