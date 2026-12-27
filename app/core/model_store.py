"""Danh mục model dịch: ghim phiên bản, tải tiếp được, kiểm SHA-256."""
from __future__ import annotations

import hashlib
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import httpx

from ..config import MODELS_DIR


@dataclass(frozen=True)
class ModelFile:
    name: str
    size: int
    sha256: str


@dataclass(frozen=True)
class ModelSpec:
    id: str
    name: str
    repo: str
    revision: str
    folder: str
    license: str
    commercial: bool
    purpose: str
    ram_gb: float
    tokenizer: str
    files: tuple[ModelFile, ...]

    @property
    def path(self) -> Path:
        return MODELS_DIR / self.folder

    @property
    def size(self) -> int:
        return sum(f.size for f in self.files)

    def ready(self) -> bool:
        return all((self.path / f.name).is_file() and (self.path / f.name).stat().st_size == f.size for f in self.files)

    def downloaded(self) -> int:
        total = 0
        for file in self.files:
            for path in (self.path / file.name, self.path / f"{file.name}.part"):
                if path.is_file():
                    total += min(path.stat().st_size, file.size)
                    break
        return total


MODELS = {
    "nllb": ModelSpec(
        "nllb", "NLLB-200 600M (INT8)", "JustFrederik/nllb-200-distilled-600M-ct2-int8",
        "302d78f00e6fdb50a1064059df7c392b735e9d05", "nllb-200-600m-int8", "CC-BY-NC-4.0", False,
        "Đọc phản hồi ngôn ngữ hiếm sang tiếng Anh trước khi chấm.", 1.0, "sentencepiece.bpe.model",
        (
            ModelFile("config.json", 159, "0c2f6fa2057c7264d052fb4a62ba3476eeae70487acddfa8e779a53a00cbf44c"),
            ModelFile("shared_vocabulary.txt", 2568098, "a132a83330f45514c2476eb81d1d69b3c41762264d16ce0a7ea982e5d6c728e5"),
            ModelFile("sentencepiece.bpe.model", 4852054, "14bb8dfb35c0ffdea7bc01e56cea38b9e3d5efcdcb9c251d6b40538e1aab555a"),
            ModelFile("model.bin", 622595991, "ed1beaf75134de7505315a5223162f56acff397eff6b50638a500d3936fe707b"),
        ),
    ),
    "madlad": ModelSpec(
        "madlad", "MADLAD-400 3B (INT8)", "Nextcloud-AI/madlad400-3b-mt-ct2-int8",
        "aa32bbdeba7880eff2096ec044cb155a340a9400", "madlad400-3b-int8", "Apache-2.0", True,
        "Dịch câu hỏi mới sang ngôn ngữ hiếm. Bộ mẫu có sẵn bản dịch nên không cần model này.", 4.0, "spiece.model",
        (
            ModelFile("config.json", 224, "90fb54962455a4e0a0bc7235c0f063d7e46d9c1a1ae003af8059809abd6aeece"),
            ModelFile("shared_vocabulary.json", 5477099, "c327551ce3ca6efc7b437e11a267f79979893332dda8a1d146e2c950815193f8"),
            ModelFile("spiece.model", 4427844, "ef11ac9a22c7503492f56d48dce53be20e339b63605983e9f27d2cd0e0f3922c"),
            ModelFile("model.bin", 2950208329, "77b9fd9ab97c1259d07089b5f854393dad81bc5fb5647d3f9a5d101c94f40daa"),
        ),
    ),
}


class DownloadStopped(Exception):
    pass


def _digest(path: Path, stop: Callable[[], bool]) -> str:
    checksum = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(8 << 20):
            if stop():
                raise DownloadStopped
            checksum.update(block)
    return checksum.hexdigest()


def download(spec: ModelSpec, progress: Callable[[int, int], None], stop: Callable[[], bool] = lambda: False) -> None:
    """Tải từng file vào `.part`, đúng SHA-256 mới đổi tên. Gọi lại thì tải tiếp phần còn thiếu."""
    spec.path.mkdir(parents=True, exist_ok=True)
    missing = spec.size - spec.downloaded()
    if shutil.disk_usage(spec.path).free < missing + (500 << 20):
        raise RuntimeError(f"Ổ đĩa không đủ chỗ, cần thêm khoảng {missing / 1e9:.1f} GB.")
    done = 0
    with httpx.Client(follow_redirects=True, timeout=httpx.Timeout(60, connect=20)) as http:
        for file in spec.files:
            final = spec.path / file.name
            if final.is_file() and final.stat().st_size == file.size:
                done += file.size
                progress(done, spec.size)
                continue
            part = spec.path / f"{file.name}.part"
            _fetch(http, spec, file, part, lambda n, base=done: progress(base + n, spec.size), stop)
            if _digest(part, stop) != file.sha256:
                part.unlink()
                raise RuntimeError(f"File {file.name} tải về không khớp mã kiểm tra. Hãy bấm tải lại.")
            part.replace(final)
            done += file.size
            progress(done, spec.size)


def _fetch(http: httpx.Client, spec: ModelSpec, file: ModelFile, part: Path,
           progress: Callable[[int], None], stop: Callable[[], bool]) -> None:
    have = part.stat().st_size if part.is_file() else 0
    if have > file.size:
        part.unlink()
        have = 0
    if have == file.size:
        return
    url = f"https://huggingface.co/{spec.repo}/resolve/{spec.revision}/{file.name}"
    headers = {"Range": f"bytes={have}-"} if have else {}
    with http.stream("GET", url, headers=headers) as response:
        if response.status_code not in (200, 206):
            raise RuntimeError(f"Hugging Face trả mã {response.status_code} khi tải {file.name}.")
        if response.status_code == 200:
            have = 0
        with part.open("ab" if have else "wb") as handle:
            for block in response.iter_bytes(1 << 20):
                if stop():
                    raise DownloadStopped
                handle.write(block)
                have += len(block)
                progress(have)
    if have != file.size:
        raise RuntimeError(f"Kết nối bị ngắt khi tải {file.name}. Bấm tải lại để tải tiếp.")
