"""Cài đặt: tạo .venv, cài gói, dò GPU, hỏi tải bộ dịch rồi tự kiểm. Chạy lại bao nhiêu lần cũng được.

Chỉ dùng thư viện chuẩn vì file này chạy trước khi có gói nào.
"""
from __future__ import annotations

import argparse
import datetime
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
LOG = ROOT / "data" / "setup.log"
SUPPORTED = ((3, 11), (3, 13))

SELF_CHECK = """
import ctranslate2, sentencepiece, fastapi, uvicorn, websockets, httpx, numpy
from app.core import suites
suite = suites._sample()
assert not suites.validate_suite(suite), "Bộ đề mẫu có lỗi."
print(f"Tự kiểm đạt: đủ gói, bộ đề mẫu có {len(suite['cases'])} ca.")
"""


def log(text: str, show: bool = True) -> None:
    if show:
        print(text, flush=True)
    with LOG.open("a", encoding="utf-8") as handle:
        handle.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {text}\n")


def run(args: list, *, show: bool = False) -> bool:
    """Chạy lệnh, ghi mọi thứ in ra vào nhật ký."""
    log("$ " + " ".join(map(str, args)), show=False)
    process = subprocess.Popen(args, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                               encoding="utf-8", errors="replace")
    for line in process.stdout:
        log(line.rstrip(), show=show)
    return process.wait() == 0


def venv_works() -> bool:
    if not PYTHON.is_file():
        return False
    check = f"import sys, pip; sys.exit(not {SUPPORTED[0]} <= sys.version_info[:2] <= {SUPPORTED[1]})"
    return subprocess.run([PYTHON, "-c", check], capture_output=True).returncode == 0


def gpu() -> str:
    if not shutil.which("nvidia-smi"):
        return "Không thấy GPU NVIDIA. Phần mềm vẫn chạy bình thường vì bộ dịch dùng CPU."
    done = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"], capture_output=True, text=True)
    if done.returncode or not done.stdout.strip():
        return "Có nvidia-smi nhưng không đọc được GPU. Bộ dịch dùng CPU nên không ảnh hưởng."
    return f"GPU: {done.stdout.strip().splitlines()[0]}. Để dành cho LLM, bộ dịch dùng CPU."


def ask(question: str, preset: bool | None) -> bool:
    if preset is not None:
        return preset
    if not sys.stdin.isatty():
        return False
    return input(f"{question} [c/K] ").strip().lower() in ("c", "co", "có", "y", "yes")


def main() -> int:
    parser = argparse.ArgumentParser(description="Cài đặt phần mềm")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--with-models", dest="models", action="store_true", default=None, help="tải cả hai bộ dịch, không hỏi")
    choice.add_argument("--no-models", dest="models", action="store_false", help="bỏ qua bước tải bộ dịch, không hỏi")
    args = parser.parse_args()

    LOG.parent.mkdir(exist_ok=True)
    log(f"Bắt đầu cài bằng Python {sys.version.split()[0]}")
    if not SUPPORTED[0] <= sys.version_info[:2] <= SUPPORTED[1]:
        log("Cần Python 3.11, 3.12 hoặc 3.13. Tải ở https://www.python.org/downloads/")
        return 1

    if venv_works():
        log("1/4 Môi trường .venv đã có.")
    else:
        log("1/4 Tạo môi trường .venv")
        if not run([sys.executable, "-m", "venv", "--clear", VENV]):
            log(f"Không tạo được .venv. Xem chi tiết ở {LOG}")
            return 1

    log("2/4 Cài các gói (lần đầu mất vài phút)")
    if not run([PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements.txt"]):
        log(f"Cài gói không thành công. Kiểm tra mạng rồi chạy lại. Chi tiết ở {LOG}")
        return 1

    log("3/4 " + gpu())
    if not run([PYTHON, "-X", "utf8", "-c", SELF_CHECK], show=True):
        log("Tự kiểm không đạt. Nếu lỗi nhắc tới DLL, cài Microsoft Visual C++ Redistributable x64 rồi chạy lại.")
        return 1

    log("4/4 Bộ dịch cho ngôn ngữ hiếm")
    if not run([PYTHON, "-X", "utf8", "-m", "tools.download_models", "--check"]):
        print("  NLLB-200 (0,6 GB) đọc phản hồi. Giấy phép CC-BY-NC-4.0, không dùng cho mục đích thương mại.")
        print("  MADLAD-400 (3 GB) dịch câu hỏi tự viết. Giấy phép Apache-2.0.")
        print("  Bộ mẫu đã có sẵn bản dịch, nên có thể bỏ qua và tải sau trong Cài đặt.")
        for model, name in (("nllb", "NLLB-200"), ("madlad", "MADLAD-400")):
            if ask(f"  Tải {name} bây giờ?", args.models):
                if subprocess.run([PYTHON, "-X", "utf8", "-m", "tools.download_models", model], cwd=ROOT).returncode:
                    log(f"Chưa tải xong {name}. Chạy lại setup.bat để tải tiếp, hoặc tải trong Cài đặt.")
    log("Xong. Mở run.bat để bắt đầu.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
