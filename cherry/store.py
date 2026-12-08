"""软件库（store）的读取、包名解析与卸载。"""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from .config import CherryPaths
from .errors import ManifestError, StoreError
from .manifest import Manifest, load_manifest


@dataclass
class Ref:
    """解析后的包名引用。

    支持的形式：

    * ``name``
    * ``name:version``
    * ``author@name``
    * ``author@name:version``
    * ``@author``（只用于搜索）
    """

    raw: str
    author: str | None = None
    name: str | None = None
    version: str | None = None
    author_only: bool = False

    def __str__(self) -> str:  # pragma: no cover - 调试用
        return self.raw


@dataclass
class InstalledPackage:
    """store 里的一个已安装软件包。"""

    author: str
    name: str
    version: str
    path: Path
    manifest: Manifest | None = None

    @property
    def vcode(self) -> int:
        return self.manifest.vcode if self.manifest is not None else 0

    @property
    def desc(self) -> str:
        return self.manifest.desc if self.manifest is not None else ""

    @property
    def full_name(self) -> str:
        return f"{self.author}@{self.name}:{self.version}"

    @property
    def author_name(self) -> str:
        return f"{self.author}@{self.name}"

    @property
    def software(self) -> Path:
        return self.path / "software"


def _version_key(version: str) -> tuple[int, ...]:
    numbers = [int(part) for part in re.findall(r"\d+", version)]
    return tuple(numbers) if numbers else (0,)


def _sort_key(package: InstalledPackage):
    return (package.vcode, _version_key(package.version), package.version.lower())


def parse_ref(text: str) -> Ref:
    """把用户输入的包名解析成 :class:`Ref`。"""
    raw = str(text).strip()
    if not raw:
        raise StoreError("软件包名不能为空")

    base = raw
    version: str | None = None
    if ":" in base:
        base, version = base.rsplit(":", 1)
        version = version.strip()
        if not version:
            raise StoreError(f"软件包名里的版本号为空: {raw}")

    author: str | None = None
    name: str | None = None
    author_only = False

    if "@" in base:
        if base.count("@") > 1:
            raise StoreError(f"软件包名格式错误（@ 过多）: {raw}")
        if base.startswith("@"):
            author = base[1:].strip()
            author_only = True
            if not author:
                raise StoreError(f"软件包名格式错误（作者名为空）: {raw}")
        else:
            author, name = (part.strip() for part in base.split("@", 1))
            if not author or not name:
                raise StoreError(f"软件包名格式错误: {raw}")
    else:
        name = base.strip()
        if not name:
            raise StoreError(f"软件包名格式错误: {raw}")

    if author_only and version is not None:
        raise StoreError(f"`@作者` 形式不能带版本号: {raw}")

    return Ref(raw=raw, author=author, name=name, version=version, author_only=author_only)


def installed_packages(paths: CherryPaths) -> list[InstalledPackage]:
    """扫描 store，返回所有已安装软件包（按名称/版本排序）。"""
    store = paths.store
    if not store.is_dir():
        return []

    def visible_dirs(parent: Path) -> list[Path]:
        return sorted(
            (p for p in parent.iterdir() if p.is_dir() and not p.name.startswith(".")),
            key=lambda p: p.name.lower(),
        )

    packages: list[InstalledPackage] = []
    for author_dir in visible_dirs(store):
        for name_dir in visible_dirs(author_dir):
            for version_dir in visible_dirs(name_dir):
                manifest: Manifest | None
                manifest_path = version_dir / "manifest.json"
                try:
                    manifest = load_manifest(manifest_path)
                except ManifestError:
                    manifest = None
                packages.append(
                    InstalledPackage(
                        author=author_dir.name,
                        name=name_dir.name,
                        version=manifest.version if manifest is not None else version_dir.name,
                        path=version_dir,
                        manifest=manifest,
                    )
                )
    return sorted(packages, key=lambda p: (p.author.lower(), p.name.lower(), _sort_key(p)))


def _filter(packages: list[InstalledPackage], ref: Ref) -> list[InstalledPackage]:
    result = packages
    if ref.author is not None:
        author_lower = ref.author.lower()
        result = [p for p in result if p.author.lower() == author_lower]
    if ref.name is not None:
        name_lower = ref.name.lower()
        result = [p for p in result if p.name.lower() == name_lower]
    if ref.version is not None:
        result = [p for p in result if p.version == ref.version]
    return result


def _ambiguous(ref: Ref, packages: list[InstalledPackage]) -> StoreError:
    ids = ", ".join(p.full_name for p in packages)
    return StoreError(
        f"软件包名 {ref.raw!r} 有多个匹配，请使用 作者名@软件名[:版本号] 指定：{ids}"
    )


def _candidates(paths: CherryPaths, ref: Ref) -> list[InstalledPackage]:
    if ref.author_only:
        raise StoreError(f"`@作者` 形式只能用于搜索: {ref.raw}")
    candidates = _filter(installed_packages(paths), ref)
    if not candidates:
        raise StoreError(f"未找到软件包: {ref.raw}")
    if ref.version is not None and len(candidates) > 1:
        raise _ambiguous(ref, candidates)
    if ref.version is None and ref.name is not None and ref.author is None:
        authors = {p.author.lower() for p in candidates}
        if len(authors) > 1:
            raise _ambiguous(ref, candidates)
    return sorted(candidates, key=_sort_key)


def resolve_one(paths: CherryPaths, ref: Ref) -> InstalledPackage:
    """解析出单个软件包；未指定版本时选 vcode 最新的。"""
    candidates = _candidates(paths, ref)
    return candidates[-1]


def resolve_many(paths: CherryPaths, ref: Ref) -> list[InstalledPackage]:
    """解析出所有匹配的软件包（卸载时使用）。"""
    return _candidates(paths, ref)


def search_packages(paths: CherryPaths, query: str | None = None) -> list[InstalledPackage]:
    """按名称/作者搜索已安装软件包。"""
    packages = installed_packages(paths)
    if not query:
        return packages
    text = query.strip()
    if not text:
        return packages
    if text.startswith("@"):
        author = text[1:].lower()
        return [p for p in packages if p.author.lower() == author]
    lowered = text.lower()
    result = []
    for package in packages:
        haystacks = (
            package.name.lower(),
            package.author.lower(),
            package.author_name.lower(),
            package.full_name.lower(),
        )
        if any(lowered in item for item in haystacks):
            result.append(package)
    return result


def uninstall(paths: CherryPaths, packages: list[InstalledPackage]) -> int:
    """删除给定软件包目录，并清理空的作者/软件名目录。"""
    count = 0
    for package in packages:
        if package.path.is_dir():
            shutil.rmtree(package.path)
            count += 1
        for parent in (package.path.parent, package.path.parent.parent):
            try:
                if parent.is_dir() and not any(parent.iterdir()):
                    parent.rmdir()
            except OSError:
                pass
    return count
