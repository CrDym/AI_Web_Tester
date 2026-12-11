#!/usr/bin/env python3
"""实验跑批脚本（冒烟版）：验证三组用例能否被正确加载与执行。

当前实现只跑 A 组（纯 selector，零 token）。
B/C 组需要真实 LLM，通过 `--with-ai` 显式开启，默认不跑。

用法：
    python tools/experiment/run.py                    # 只跑 A 组
    python tools/experiment/run.py --with-ai          # 三组都跑（消耗 token）
    python tools/experiment/run.py --variant mild     # 只跑某个变体
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.experiment.cases import build_a_script, build_b_case, build_c_case  # noqa: E402
from tools.experiment.serve import start  # noqa: E402

VARIANTS = ("default", "mild", "aggressive")


def variant_url(base: str, variant: str) -> str:
    return base + "/" if variant == "default" else f"{base}/?variant={variant}"


def run_a_group(base: str, variant: str) -> Dict[str, str]:
    """跑 A 组（纯 selector），返回 {"结果": ..., "耗时": ...}。"""
    script = build_a_script(variant_url(base, variant))
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "test_a.py"
        f.write_text(script, encoding="utf-8")
        r = subprocess.run(
            [str(ROOT / "venv" / "bin" / "python"), "-m", "pytest", str(f), "-q", "--no-header"],
            capture_output=True, text=True, timeout=300, cwd=tmp,
        )
    last = (r.stdout or "").strip().splitlines()[-1] if (r.stdout or "").strip() else ""
    return {"结果": "通过" if r.returncode == 0 else "失败", "摘要": last[:80]}


def summarize(rows: Dict[str, Dict[str, Dict[str, str]]]) -> None:
    print()
    print(f"{'变体':<12}{'A 组（纯 selector）':<26}")
    print("-" * 40)
    for v in VARIANTS:
        a = rows.get(v, {}).get("A", {})
        print(f"{v:<12}{a.get('结果', '-') + '  ' + a.get('摘要', ''):<26}")


def main() -> int:
    ap = argparse.ArgumentParser(description="对照实验跑批")
    ap.add_argument("--variant", choices=VARIANTS, help="限定单个变体")
    ap.add_argument("--with-ai", action="store_true", help="同时跑 B/C 组（需要真实模型，消耗 token）")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    args = ap.parse_args()

    variants: List[str] = [args.variant] if args.variant else list(VARIANTS)

    srv, port, _ = start(0)
    base = f"http://127.0.0.1:{port}"
    rows: Dict[str, Dict[str, Dict[str, str]]] = {}
    try:
        for v in variants:
            rows.setdefault(v, {})
            print(f"跑 A 组 / {v} ...", flush=True)
            rows[v]["A"] = run_a_group(base, v)
    finally:
        srv.shutdown()

    if args.with_ai:
        # B/C 组需要真实模型与后端，这里只给出待导入的用例定义，避免误烧 token
        print()
        print("B/C 组用例已生成，请通过控制台导入后运行：")
        print(json.dumps([build_b_case("实验-B组-纯意图"), build_c_case("实验-C组-混合")],
                         ensure_ascii=False, indent=2))

    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        summarize(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
