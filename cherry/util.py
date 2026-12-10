"""cherry 的小工具函数。"""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .errors import PackageError


@contextmanager
def pushd(path: Path) -> Iterator[None]:
    """临时切换当前工作目录。"""
    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


def decode_bytes(data: bytes) -> str:
    """尽量宽容地把字节解码成文本（兼容 BOM / 非 UTF-8 内容）。"""
    for encoding in ("utf-8-sig", "utf-8", "gbk"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def read_text(path: Path) -> str:
    """尽量宽容地读取文本文件（兼容 BOM / 非 UTF-8 字节）。"""
    return decode_bytes(path.read_bytes())


def safe_join(root: Path, relative: str) -> Path:
    """把包内的相对路径安全地拼到 ``root`` 下，拒绝绝对路径与 ``..``。"""
    text = str(relative).replace("\\", "/").strip()
    while text.startswith("./"):
        text = text[2:]
    if not text:
        raise PackageError("文件路径为空")
    candidate = Path(text)
    if candidate.is_absolute() or any(part == ".." for part in candidate.parts):
        raise PackageError(f"非法的包内路径: {relative!r}")
    target = (root / candidate).resolve()
    try:
        target.relative_to(root.resolve())
    except ValueError as exc:
        raise PackageError(f"非法的包内路径: {relative!r}") from exc
    return target


def root_file(root: Path, name: str) -> Path | None:
    """在 ``root`` 的直属文件里按字面文件名查找，不把 ``name`` 当路径。

    ``manifest.json`` 里的 ``readme`` / ``license`` 以及 ``dkrun`` 的配方文件名
    只支持与 manifest 同目录的文件，所以 ``script/readme.txt`` 会被当成一个完整的
    文件名，而不是子目录里的文件。
    """
    text = str(name).strip()
    if not text or text in {".", ".."}:
        return None
    if any(char in text for char in ("/", "\\", "\0")):
        return None
    candidate = root / text
    try:
        if candidate.resolve().parent != root.resolve() or not candidate.is_file():
            return None
    except OSError:
        return None
    return candidate


def normalize_zip_name(name: str) -> str:
    """把 zip 成员名规范成 ``/`` 分隔、无前导 ``./`` 的形式。"""
    text = name.replace("\\", "/").strip()
    while text.startswith("./"):
        text = text[2:]
    return text


def is_within(path: Path, root: Path) -> bool:
    """``path`` 是否位于 ``root`` 之内（含相等）。"""
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True
