#!/usr/bin/env python3
"""跑实验的 B/C 组：起隔离后端 → 导入 SOLO 用例 → 触发运行 → 等待终态并汇总。

与 run.py 的区别：run.py 跑的是 A 组（纯 Playwright，无后端）；
本脚本跑的是 B/C 组，必须经过 SOLO 的完整链路（含 AI 定位/自愈），会产生 token 消耗。

用法：
    # 只跑 B 组、默认版本（最省，验证"纯意图"是否可行）
    python tools/experiment/run_ai.py --group B

    # B/C 两组、三个变体都跑
    python tools/experiment/run_ai.py --group BC --all-variants

    # 指定模型（默认读 .env 的 OPENAI_MODEL_NAME）
    python tools/experiment/run_ai.py --group B --model glm-5.3
"""
import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.experiment.cases import build_b_case, build_c_case  # noqa: E402
from tools.experiment.serve import start  # noqa: E402

VARIANTS = ("default", "mild", "aggressive")
USER, PWD = "exp_user", "ExpPass123!"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_http(url: str, proc, log: Path, timeout: float = 120) -> None:
    end = time.time() + timeout
    last = None
    while time.time() < end:
        if proc.poll() is not None:
            raise RuntimeError(f"进程退出: {url}\n{log.read_text(errors='ignore')[-2000:]}")
        try:
            with urllib.request.urlopen(url, timeout=1.5) as r:
                if 200 <= r.status < 500:
                    return
        except urllib.error.HTTPError as e:
            if 200 <= e.code < 500:
                return
            last = e
        except Exception as e:
            last = e
        time.sleep(0.3)
    raise RuntimeError(f"等待超时 {url}: {last}")


def api(base: str, path: str, token: Optional[str] = None, method: str = "GET", body: Any = None) -> Any:
    h = {"Content-Type": "application/json"}
    if token:
        h["Authorization"] = "Bearer " + token
    req = urllib.request.Request(
        base + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers=h,
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


class SoloEnv:
    """隔离的 SOLO 后端，用完即销毁。"""

    def __init__(self, model: str):
        self.tmp = Path(tempfile.mkdtemp(prefix="exp_ai_", dir="/private/var/folders/r6/l7j8qyfs3vb0qfr01kcsq1jh0000gn/T/opencode"))
        self.port = free_port()
        self.base = f"http://127.0.0.1:{self.port}"
        self.model = model
        self.proc = None
        self.token = None

    def __enter__(self):
        # 关键：把 web_server 与 src 复制进沙箱。
        # backend 的 PROJECT_ROOT 由代码位置推导，指向沙箱后就不会读到真实仓库的 .env，
        # 否则 runner 的 load_env(override=True) 会用 .env 里的模型名覆盖实验指定的模型。
        sandbox = self.tmp / "sandbox"
        shutil.copytree(ROOT / "web_server", sandbox / "web_server")
        shutil.copytree(ROOT / "src", sandbox / "src")
        prompts = sandbox / "src" / "ai_tester" / "prompts"

        # 沙箱里没有 .env，所以必须显式把凭据传进子进程环境；
        # 否则后端会把 AI 能力整体关闭（_ai_enabled=False），自愈根本不会发生。
        from dotenv import dotenv_values
        creds = dotenv_values(ROOT / ".env")
        api_key = (creds.get("OPENAI_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip()
        api_base = (creds.get("OPENAI_API_BASE") or os.environ.get("OPENAI_API_BASE") or "").strip()
        if not api_key:
            raise RuntimeError("实验需要 OPENAI_API_KEY（从仓库 .env 读取），当前为空")

        env = os.environ.copy()
        env.update({
            "OPENAI_API_KEY": api_key,
            "OPENAI_API_BASE": api_base,
            "OPENAI_MODEL_NAME": self.model,
            "AI_TESTER_PROMPTS_DIR": str(prompts),
            "AI_TESTER_WS_PORT": str(self.port),
            "AI_TESTER_RUN_TIMEOUT_SECONDS": "180",
            "AI_TESTER_IGNORE_CACHE": "1",  # 实验必须每次真跑，不吃缓存
            "PYTHONPATH": str(sandbox),
        })
        self.log = self.tmp / "backend.log"
        self.proc = subprocess.Popen(
            [str(ROOT / "venv" / "bin" / "python"), "-m", "uvicorn", "app:app",
             "--host", "127.0.0.1", "--port", str(self.port)],
            cwd=str(sandbox / "web_server"), env=env,
            stdout=open(self.log, "w"), stderr=subprocess.STDOUT, text=True,
        )
        wait_http(f"{self.base}/api/auth/me", self.proc, self.log)
        try:
            api(self.base, "/api/auth/setup", None, "POST", {"username": USER, "password": PWD})
        except urllib.error.HTTPError as e:
            if e.code != 409:
                raise
        self.token = api(self.base, "/api/auth/login", None, "POST",
                         {"username": USER, "password": PWD})["token"]
        return self

    def __exit__(self, *exc):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def import_case(self, case: Dict[str, Any]) -> str:
        created = api(self.base, "/api/cases", self.token, "POST", {
            "name": case["name"],
            "start_url": case["start_url"],
            "steps": case["steps"],
            "tags": ["experiment"],
            "variables": {},
            "dataset": [],
        })
        return created["id"]

    def run_to_end(self, case_id: str, timeout: float = 240) -> Dict[str, Any]:
        rid = api(self.base, "/api/run/" + urllib.parse.quote(case_id, safe=""), self.token, "POST")["run_id"]
        end = time.time() + timeout
        meta: Dict[str, Any] = {}
        while time.time() < end:
            meta = api(self.base, "/api/runs/" + urllib.parse.quote(rid, safe=""), self.token)
            if meta.get("status") in ("completed", "failed", "stopped", "timeout"):
                return meta
            time.sleep(1.5)
        meta.setdefault("status", "timeout(script)")
        return meta


def summarize(meta: Dict[str, Any]) -> Dict[str, Any]:
    usage = meta.get("token_usage") or {}
    return {
        "status": meta.get("status"),
        "passed_via_heal": bool(meta.get("passed_via_heal")),
        "heal_events": len(meta.get("heal_events") or []),
        "duration_s": round((meta.get("duration_ms") or 0) / 1000, 1),
        "tokens": usage.get("total_tokens", 0),
        "failure": (meta.get("failure_reason") or {}).get("category"),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="跑 B/C 组实验")
    ap.add_argument("--group", choices=["B", "C", "BC"], default="B")
    ap.add_argument("--variant", choices=VARIANTS, default="default")
    ap.add_argument("--all-variants", action="store_true")
    ap.add_argument("--model", default=None)
    ap.add_argument("--bug", default=None, help="注入缺陷，例如 save-noop")
    args = ap.parse_args()

    sys.path.insert(0, str(ROOT))
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    model = args.model or os.environ.get("OPENAI_MODEL_NAME") or ""
    if not model:
        sys.exit("需要在 .env 或 --model 指定模型")

    groups: List[str] = list(args.group) if args.group != "BC" else ["B", "C"]
    variants: List[str] = list(VARIANTS) if args.all_variants else [args.variant]

    srv, site_port, _ = start(0)
    site_base = f"http://127.0.0.1:{site_port}"
    rows: List[Dict[str, Any]] = []
    try:
        with SoloEnv(model) as solo:
            for variant in variants:
                url = site_base + "/" if variant == "default" else f"{site_base}/?variant={variant}"
                if args.bug:
                    url += ("&" if "?" in url else "?") + f"bug={args.bug}"
                for g in groups:
                    case = build_b_case(f"实验-{g}组-{variant}") if g == "B" else build_c_case(f"实验-{g}组-{variant}")
                    case["start_url"] = url
                    print(f"跑 {g} 组 / {variant} / bug={args.bug or '无'} ...", flush=True)
                    cid = solo.import_case(case)
                    meta = solo.run_to_end(cid)
                    row = {"group": g, "variant": variant, "bug": args.bug or "", **summarize(meta)}
                    rows.append(row)
                    print("   ", row, flush=True)
    finally:
        srv.shutdown()

    print()
    print(f"{'组':<3}{'变体':<12}{'状态':<12}{'自愈':<6}{'耗时':<8}{'tokens':<8}")
    print("-" * 52)
    for r in rows:
        print(f"{r['group']:<3}{r['variant']:<12}{str(r['status']):<12}{r['heal_events']:<6}{r['duration_s']:<8}{r['tokens']:<8}")
    if len(rows) > 1:
        print()
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
