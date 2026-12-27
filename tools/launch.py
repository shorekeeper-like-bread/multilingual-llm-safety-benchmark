"""Chạy phần mềm: chọn cổng trống, chờ máy chủ sẵn sàng rồi mới mở trình duyệt."""
from __future__ import annotations

import argparse
import json
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import uvicorn  # noqa: E402

from app.config import APP_ID, DEFAULT_PORT  # noqa: E402


def is_ours(port: int) -> bool:
    """Cổng này đang do một bản khác của chính phần mềm giữ."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://127.0.0.1:{port}/api/health", timeout=2) as response:
            return json.load(response).get("app") == APP_ID
    except (OSError, ValueError, AttributeError):
        return False


def bind(port: int) -> socket.socket | None:
    sock = socket.socket()
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        sock.bind(("127.0.0.1", port))
        return sock
    except OSError:
        sock.close()
        return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Kiểm định an toàn LLM đa ngôn ngữ")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    ports = range(args.port, args.port + 10)
    # Cổng trống thì giữ được ngay; chỉ hỏi thăm cổng đang bận, vì gọi vào cổng đóng mất 2 giây trên Windows.
    held = {p: bind(p) for p in ports}
    running = next((p for p, s in held.items() if s is None and is_ours(p)), None)
    port, sock = next(((p, s) for p, s in held.items() if s), (0, None))
    for other in held.values():
        if other and (running or other is not sock):
            other.close()
    if running:
        print(f"Phần mềm đang chạy sẵn ở http://127.0.0.1:{running}")
        if not args.no_browser:
            webbrowser.open(f"http://127.0.0.1:{running}")
        return 0
    if sock is None:
        print(f"Các cổng {ports[0]} đến {ports[-1]} đều đang bận. Hãy tắt bớt chương trình rồi chạy lại.")
        return 1

    from app.main import create_app

    server = uvicorn.Server(uvicorn.Config(create_app(), log_level="warning", ws_max_size=1 << 20, timeout_graceful_shutdown=5))

    def announce() -> None:
        while not server.started:
            if server.should_exit:
                return
            time.sleep(0.05)
        print(f"Đang chạy ở http://127.0.0.1:{port}\nGiữ cửa sổ này mở khi dùng. Bấm Ctrl+C để tắt.", flush=True)
        if not args.no_browser:
            webbrowser.open(f"http://127.0.0.1:{port}")

    threading.Thread(target=announce, daemon=True).start()
    try:
        server.run(sockets=[sock])
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
