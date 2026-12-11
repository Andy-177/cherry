"""``install.lua`` 的轻量构建助手：``dl`` / ``unzip`` / ``push`` / ``copy`` / ``runshell``。

这些能力由 cherry 自己实现，**不依赖 devkit**。其中 ``dl`` / ``unzip`` /
``push`` / ``runshell`` 对应 devkit 配方里的一小部分字段；``copy`` 不是 devkit
配方能力，而是 cherry 额外提供的文件复制助手。与配方不同，这里只接受最简单的
一层参数，例如 ``dl(url)``、``unzip(file)``、``push(folder)``、
``copy(file, folder)``、``runshell(command)``。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import zipfile
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from .errors import InstallError, PackageError
from .progress import ProgressBar
from .util import is_within, normalize_zip_name, safe_join

_CHUNK = 1024 * 256


def filename_for(url: str) -> str:
    """从下载链接推导本地文件名。"""
    name = Path(unquote(urlparse(url).path)).name
    return name or "download.bin"


def download(url: Any, cache_dir: Path) -> Path:
    """下载 ``url`` 到 ``cache_dir``，返回本地文件路径。"""
    link = str(url).strip()
    if not link:
        raise InstallError("dl() 需要下载链接")
    cache_dir.mkdir(parents=True, exist_ok=True)
    name = filename_for(link)
    target = cache_dir / name

    if target.is_file():
        print(f"文件已存在，跳过下载: {name}")
        return target

    print(f"正在下载{name}", flush=True)
    try:
        from littledl import download_file_sync
    except ImportError as exc:  # pragma: no cover - 依赖缺失时给出清晰提示
        raise InstallError("dl() 需要 littledl，请先安装：pip install littledl") from exc

    try:
        with ProgressBar(name) as bar:
            path = Path(
                download_file_sync(
                    link,
                    save_path=str(cache_dir),
                    filename=name,
                    progress_callback=bar,
                    resume=False,
                )
            )
    except Exception as exc:  # littledl 定义了自己的异常体系
        if target.is_file():
            target.unlink(missing_ok=True)
        raise InstallError(f"下载 {link} 失败: {exc}") from exc

    if not path.is_file():
        raise InstallError(f"下载完成但找不到文件: {path}")
    if not is_within(path.resolve(), cache_dir.resolve()):
        raise InstallError(f"下载结果不在 cache 目录内: {path}")
    return path


def unzip(name: Any, cache_dir: Path) -> Path:
    """解压 ``cache_dir`` 下的 zip，返回解压后的目录。

    默认是自动模式：

    * 压缩包内部是平铺的（类似 cherry 包）时，解压到以压缩包文件名命名的
      子目录，例如 ``tool.zip`` -> ``cache/tool/``；
    * 内部第一层只有一个文件夹、且同级没有其它文件或文件夹时，直接把这个
      文件夹提取到 cache 下，例如 ``tool-main/...`` -> ``cache/tool-main/...``；
    * 其它情况同样解压到以压缩包文件名命名的子目录。
    """
    cache_dir.mkdir(parents=True, exist_ok=True)
    source = _cache_path(cache_dir, name, what="unzip() 的 zip 文件")
    if not source.is_file():
        raise InstallError(f"unzip() 找不到文件: {source}")

    print(f"正在解压{source.name}", flush=True)
    try:
        with zipfile.ZipFile(source) as archive:
            entries = _validated_entries(archive, source)
            wrapper = _single_root_dir(entries)
            target_name = wrapper or source.stem or source.name
            target = cache_dir / target_name
            _reset_target(target)
            _extract_entries(archive, entries, target, strip=wrapper, label=source.name)
    except InstallError:
        raise
    except zipfile.BadZipFile as exc:
        raise InstallError(f"{source} 不是合法的 zip 文件: {exc}") from exc
    except OSError as exc:
        raise InstallError(f"解压 {source} 失败: {exc}") from exc
    return target


def push(folder: Any, cache_dir: Path, softwares_dir: Path) -> Path:
    """把 cache 下的一个文件夹连带内容复制到 ``softwares/``。"""
    source = _cache_path(cache_dir, folder, what="push() 的文件夹")
    if not source.is_dir():
        raise InstallError(f"push() 找不到文件夹: {source}")

    softwares_dir.mkdir(parents=True, exist_ok=True)
    target = softwares_dir / source.name
    try:
        if target.exists():
            _remove(target)
        shutil.copytree(source, target)
    except OSError as exc:
        raise InstallError(f"push({source.name!r}) 复制失败: {exc}") from exc
    return target


def copy(source_name: Any, dest_rel: Any, cache_dir: Path, softwares_dir: Path) -> Path:
    """把 cache 下的文件/文件夹复制到 ``softwares/<dest_rel>/...``。

    例如 ``copy("bin\\example.exe", "win_amd64\\bin")`` 会把
    ``<cache_dir>/bin/example.exe`` 复制到
    ``<softwares_dir>/win_amd64/bin/example.exe``。
    """
    source = _cache_path(cache_dir, source_name, what="copy() 的源路径")
    if not source.exists():
        raise InstallError(f"copy() 找不到源: {source}")

    dest_text = str(dest_rel).strip()
    if not dest_text:
        raise InstallError("copy() 的目标路径不能为空")
    try:
        dest_base = safe_join(softwares_dir, dest_text)
    except PackageError as exc:
        raise InstallError(f"copy() 的目标路径非法: {dest_text}") from exc
    dest_base_resolved = dest_base.resolve()
    if not is_within(dest_base_resolved, softwares_dir.resolve()):
        raise InstallError(f"copy() 的目标路径必须位于 softwares 目录内: {dest_text}")

    softwares_dir.mkdir(parents=True, exist_ok=True)
    target = dest_base_resolved / source.name
    try:
        if target.exists():
            _remove(target)
        if source.is_dir():
            shutil.copytree(source, target)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    except OSError as exc:
        raise InstallError(f"copy({source.name!r}) 复制失败: {exc}") from exc
    return target


def run_shell(command: Sequence[Any], cwd: Path) -> int:
    """在 ``cwd`` 目录里执行一条 shell 命令，返回退出码。

    执行前始终打印实际使用的工作目录和命令，方便用户了解流程。
    """
    if isinstance(command, (str, bytes)):
        parts = [command]
    else:
        parts = list(command)
    if not parts:
        raise InstallError("runshell() 需要一条命令")
    for part in parts:
        if isinstance(part, (dict, list, tuple)):
            raise InstallError("runshell() 只接受一层命令列表，例如 {\"echo\", \"hello\"}")
    line = " ".join(str(part) for part in parts)

    print(f"工作目录: {cwd}", flush=True)
    print(f"执行命令: {line}", flush=True)

    cwd.mkdir(parents=True, exist_ok=True)
    try:
        result = subprocess.run(line, cwd=str(cwd), shell=True)
    except OSError as exc:
        raise InstallError(f"runshell() 无法执行 {line}: {exc}") from exc
    if result.returncode != 0:
        raise InstallError(f"runshell() 执行失败 (退出码 {result.returncode}): {line}")
    return result.returncode


# --------------------------------------------------------------------- 内部


def _cache_path(cache_dir: Path, name: Any, *, what: str) -> Path:
    """把名字解析成 cache 内的路径；拒绝跳出 cache 的路径。"""
    text = str(name).strip()
    if not text:
        raise InstallError(f"{what}不能为空")

    candidate = Path(text).expanduser()
    if candidate.is_absolute():
        resolved = candidate.resolve()
        if not is_within(resolved, cache_dir.resolve()):
            raise InstallError(f"{what}必须位于 cache 目录内: {text}")
        return resolved

    try:
        return safe_join(cache_dir, text)
    except PackageError as exc:
        raise InstallError(f"{what}非法: {text}") from exc


def _validated_entries(
    archive: zipfile.ZipFile, source: Path
) -> list[tuple[zipfile.ZipInfo, list[str]]]:
    """校验所有 zip 成员路径，返回 ``(成员, 路径片段)`` 列表。"""
    entries: list[tuple[zipfile.ZipInfo, list[str]]] = []
    for info in archive.infolist():
        raw = info.filename
        name = normalize_zip_name(raw)
        if not name:
            continue
        if name.startswith("/"):
            raise InstallError(f"{source}: zip 里的 {raw!r} 是绝对路径")
        parts = [part for part in name.split("/") if part not in ("", ".")]
        if not parts:
            continue
        if any(part == ".." for part in parts):
            raise InstallError(f"{source}: zip 里的 {raw!r} 包含非法路径片段")
        entries.append((info, parts))
    return entries


def _single_root_dir(entries: Sequence[tuple[zipfile.ZipInfo, list[str]]]) -> str | None:
    """如果第一层只有一个文件夹且内部有内容，返回这个文件夹名。"""
    roots = {parts[0] for _, parts in entries if parts}
    has_nested = any(len(parts) > 1 for _, parts in entries)
    if len(roots) == 1 and has_nested:
        return next(iter(roots))
    return None


def _reset_target(target: Path) -> None:
    if target.exists():
        _remove(target)


def _remove(target: Path) -> None:
    if target.is_dir() and not target.is_symlink():
        shutil.rmtree(target)
    else:
        target.unlink()


def _extract_entries(
    archive: zipfile.ZipFile,
    entries: Sequence[tuple[zipfile.ZipInfo, list[str]]],
    target: Path,
    *,
    strip: str | None,
    label: str,
) -> None:
    """把成员写入 ``target``；``strip`` 非空时去掉这一层目录。"""
    root = target.resolve()
    root.mkdir(parents=True, exist_ok=True)

    planned: list[tuple[zipfile.ZipInfo, Path]] = []
    for info, parts in entries:
        rest = parts[1:] if strip and parts and parts[0] == strip else parts
        relative = "/".join(rest)
        destination = (root / relative).resolve() if relative else root
        if not is_within(destination, root):
            raise InstallError(f"{label}: zip 里的 {info.filename!r} 解压后会跑到目标目录之外")
        planned.append((info, destination))

    total = sum(info.file_size for info, destination in planned if not info.is_dir())
    written = 0
    with ProgressBar(label) as bar:
        bar.update(0, total)
        for info, destination in planned:
            if info.is_dir() or not destination.name:
                destination.mkdir(parents=True, exist_ok=True)
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, open(destination, "wb") as sink:
                while chunk := source.read(_CHUNK):
                    sink.write(chunk)
                    written += len(chunk)
                    bar.update(written, total)
            _restore_mtime(destination, info)
        bar.update(max(written, total), total)


def _restore_mtime(target: Path, info: zipfile.ZipInfo) -> None:
    try:
        stamp = datetime(*info.date_time).timestamp()
        os.utime(target, (stamp, stamp))
    except (ValueError, OverflowError, OSError):
        pass
