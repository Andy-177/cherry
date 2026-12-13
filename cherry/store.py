"""软件库（store）的读取、包名解析与卸载。"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from .config import CherryPaths
from .errors import ManifestError, StoreError
from .manifest import Manifest, load_manifest
from .refs import Ref, parse_ref
from .uninstaller import run_uninstall_script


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


def _sort_key(package: InstalledPackage):
    """新旧只由 vcode 决定。"""
    return package.vcode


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
    """执行每个包的 uninstall.lua，然后删除目录并清理空的作者/软件名目录。"""
    count = 0
    for package in packages:
        if package.path.is_dir():
            run_uninstall_script(package.path)
            shutil.rmtree(package.path)
            count += 1
        for parent in (package.path.parent, package.path.parent.parent):
            try:
                if parent.is_dir() and not any(parent.iterdir()):
                    parent.rmdir()
            except OSError:
                pass
    return count
