"""Tải bộ dịch từ dòng lệnh:  .venv\\Scripts\\python.exe -m tools.download_models nllb madlad"""
from __future__ import annotations

import argparse
import sys

from app.core.model_store import MODELS, download


def main() -> int:
    parser = argparse.ArgumentParser(description="Tải bộ dịch")
    parser.add_argument("models", nargs="*", help="nllb, madlad")
    parser.add_argument("--check", action="store_true", help="chỉ kiểm tra đã có đủ hai bộ chưa")
    args = parser.parse_args()
    if args.check:
        for spec in MODELS.values():
            print(f"{spec.name}: {'đã có' if spec.ready() else 'chưa có'}")
        return 0 if all(spec.ready() for spec in MODELS.values()) else 1
    unknown = [m for m in args.models if m not in MODELS]
    if unknown or not args.models:
        parser.error(f"Chọn trong: {', '.join(MODELS)}")
    for spec in (MODELS[m] for m in args.models):
        shown = -1

        def progress(done: int, total: int) -> None:
            nonlocal shown
            percent = done * 100 // total
            if percent != shown:
                shown = percent
                print(f"\r{spec.name}: {percent}% của {total / 1e9:.2f} GB", end="", flush=True)

        try:
            download(spec, progress)
        except KeyboardInterrupt:
            print("\nĐã dừng. Lần sau sẽ tải tiếp từ chỗ này.")
            return 1
        except Exception as error:  # mạng lỗi có nhiều kiểu, người dùng chỉ cần biết lý do và cách thử lại
            print(f"\n{error}")
            return 1
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
