#!/usr/bin/env python3
"""实验靶场的极简静态服务器。

用途：给对照实验提供一个“可以故意改版”的页面。
不依赖任何第三方库，只用标准库。

用法：
    python tools/experiment/serve.py                 # 默认端口 8899
    python tools/experiment/serve.py --port 9000
    python tools/experiment/serve.py --port 0        # 随机端口，启动后打印实际端口

访问：
    http://127.0.0.1:8899/                    默认版本
    http://127.0.0.1:8899/?variant=mild       温和改版
    http://127.0.0.1:8899/?variant=aggressive 激进改版
"""
import argparse
import http.server
import socketserver
import threading
from pathlib import Path

SITE_DIR = Path(__file__).resolve().parent / "site"


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(SITE_DIR), **kwargs)

    def log_message(self, fmt, *args):
        # 实验期间静默，避免刷屏
        pass


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def start(port: int = 0) -> tuple[Server, int, threading.Thread]:
    """在后台线程启动服务器，返回 (server, 实际端口, 线程)。"""
    srv = Server(("127.0.0.1", port), Handler)
    actual = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, actual, t


def main() -> int:
    ap = argparse.ArgumentParser(description="实验靶场静态服务器")
    ap.add_argument("--port", type=int, default=8899, help="端口，0 表示随机")
    args = ap.parse_args()

    srv, port, _ = start(args.port)
    print(f"实验靶场已启动: http://127.0.0.1:{port}/")
    print(f"  默认版本:     http://127.0.0.1:{port}/")
    print(f"  温和改版:     http://127.0.0.1:{port}/?variant=mild")
    print(f"  激进改版:     http://127.0.0.1:{port}/?variant=aggressive")
    print("按 Ctrl+C 停止。")
    try:
        while True:
            threading.Event().wait(1)
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        srv.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
