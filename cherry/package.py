"""cherry 软件包文件（``.zip`` / ``.chy``）。

``.chy`` 与 ``.zip`` 的唯一区别是文件开头多出 3 个字节 ``63 68 79``
（即 ASCII 的 ``chy``），去掉后就是普通 zip。这里在读取时统一处理。
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Iterator

from .errors import ManifestError, PackageError
from .manifest import Manifest, parse_manifest
from .util import decode_bytes, normalize_zip_name

CHY_MAGIC = b"chy"


class PackageArchive:
    """一个尚未安装的 cherry 软件包。"""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        if not self.path.is_file():
            raise PackageError(f"软件包不存在: {self.path}")
        try:
            self.raw = self.path.read_bytes()
        except OSError as exc:
            raise PackageError(f"无法读取软件包 {self.path}: {exc}") from exc

        suffix = self.path.suffix.lower()
        if self.raw.startswith(CHY_MAGIC):
            self.zip_data = self.raw[len(CHY_MAGIC) :]
            self.format = "chy"
        else:
            if suffix == ".chy":
                raise PackageError(f"{self.path} 不是合法的 chy 文件（缺少 chy 魔数）")
            self.zip_data = self.raw
            self.format = "zip"

        self.sha256 = hashlib.sha256(self.raw).hexdigest()

        try:
            with zipfile.ZipFile(io.BytesIO(self.zip_data)) as archive:
                self._members = {
                    normalize_zip_name(info.filename): info for info in archive.infolist()
                }
                self._names = list(self._members)
        except zipfile.BadZipFile as exc:
            raise PackageError(f"{self.path} 不是合法的 zip 文件: {exc}") from exc

        self.prefix = self._detect_prefix()
        self.manifest = self._load_manifest()

    # ------------------------------------------------------------------ 内部

    def _open_zip(self) -> zipfile.ZipFile:
        return zipfile.ZipFile(io.BytesIO(self.zip_data))

    def _detect_prefix(self) -> str:
        if "manifest.json" in self._members:
            return ""
        candidates: set[str] = set()
        for name in self._names:
            if name.endswith("/manifest.json"):
                parent = name[: -len("/manifest.json")]
                if parent:
                    candidates.add(parent + "/")
        if not candidates:
            raise PackageError(f"{self.path} 里找不到 manifest.json")
        if len(candidates) > 1:
            joined = ", ".join(sorted(candidates))
            raise PackageError(f"{self.path} 里有多个 manifest.json，无法确定包根目录: {joined}")
        return next(iter(candidates))

    def _load_manifest(self) -> Manifest:
        text = self.read_text("manifest.json")
        try:
            raw = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ManifestError(f"{self.path} 里的 manifest.json 不是合法 JSON: {exc}") from exc
        return parse_manifest(raw, f"{self.path}:manifest.json")

    def _member_for(self, relative: str) -> str | None:
        text = normalize_zip_name(relative)
        while text.startswith("./"):
            text = text[2:]
        if not text:
            return None
        candidates = [text]
        if self.prefix:
            candidates.insert(0, self.prefix + text)
        for candidate in candidates:
            if candidate in self._members:
                return candidate
        lowered = {name.lower(): name for name in self._members}
        for candidate in candidates:
            found = lowered.get(candidate.lower())
            if found is not None:
                return found
        return None

    def _read_bytes(self, relative: str) -> bytes:
        member = self._member_for(relative)
        if member is None:
            raise PackageError(f"{self.path} 里找不到文件: {relative}")
        try:
            with self._open_zip() as archive:
                return archive.read(self._members[member])
        except (KeyError, OSError, zipfile.BadZipFile) as exc:
            raise PackageError(f"读取 {self.path}:{relative} 失败: {exc}") from exc

    # ------------------------------------------------------------------ 对外

    def read_text(self, relative: str | None) -> str | None:
        """读取包内文本文件；``relative`` 为 None 时返回 None。"""
        if relative is None:
            return None
        return decode_bytes(self._read_bytes(relative))

    def readme_text(self) -> str | None:
        return self.read_text(self.manifest.readme)

    def license_text(self) -> str | None:
        return self.read_text(self.manifest.license)

    def extract_to(self, dest: Path) -> Path:
        """把包内容安全地解压到 ``dest``，返回实际包根目录。"""
        dest = Path(dest)
        dest.mkdir(parents=True, exist_ok=True)
        root = dest.resolve()

        try:
            with self._open_zip() as archive:
                for info in archive.infolist():
                    name = normalize_zip_name(info.filename)
                    if not name:
                        continue
                    parts = [part for part in name.split("/") if part not in ("", ".")]
                    if any(part == ".." for part in parts) or name.startswith("/"):
                        raise PackageError(f"{self.path}: zip 里的 {info.filename!r} 是非法路径")
                    target = (root / name).resolve()
                    if not _is_relative_to(target, root):
                        raise PackageError(
                            f"{self.path}: zip 里的 {info.filename!r} 解压后会跑到目标目录之外"
                        )
                    if info.is_dir() or name.endswith("/"):
                        target.mkdir(parents=True, exist_ok=True)
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(info) as source, open(target, "wb") as sink:
                        shutil.copyfileobj(source, sink)
                    _restore_mtime(target, info)
        except zipfile.BadZipFile as exc:
            raise PackageError(f"{self.path} 解压失败: {exc}") from exc
        except OSError as exc:
            raise PackageError(f"{self.path} 解压失败: {exc}") from exc

        package_root = dest / self.prefix if self.prefix else dest
        if not package_root.is_dir():
            raise PackageError(f"{self.path} 解压后找不到包根目录: {package_root}")
        return package_root


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _restore_mtime(target: Path, member: zipfile.ZipInfo) -> None:
    try:
        stamp = datetime(*member.date_time).timestamp()
        os.utime(target, (stamp, stamp))
    except (ValueError, OverflowError, OSError):
        pass


def iter_members(archive: PackageArchive) -> Iterator[str]:
    """遍历包内成员名（测试/调试用）。"""
    yield from archive._names
