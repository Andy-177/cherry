"""软件包的安装流程与 ``install.lua`` 的专属函数。"""

from __future__ import annotations

import shutil
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import dkb, install_tools
from .config import CherryPaths
from .errors import CherryError, InstallError
from .lua import lua_sequence, run_script
from .manifest import Manifest
from .package import PackageArchive
from .store import installed_packages
from .util import pushd, root_file


@dataclass
class InstallContext:
    """一次 ``install.lua`` 执行期间可用的安装器函数。"""

    package_root: Path
    manifest: Manifest
    paths: CherryPaths
    installed: bool = False
    installed_path: Path | None = None

    # ------------------------------------------------------------ Lua 专属函数

    @property
    def cache_dir(self) -> Path:
        """包内用于存放下载/解压产物的 cache 目录。"""
        return self.package_root / "cache"

    def dl(self, url: Any) -> str:
        """下载文件到包内的 ``cache/``，返回本地路径。"""
        return str(install_tools.download(url, self.cache_dir))

    def unzip(self, name: Any) -> str:
        """解压 ``cache/`` 下的 zip，返回解压后的目录。"""
        return str(install_tools.unzip(name, self.cache_dir))

    def push(self, folder: Any) -> str:
        """把 ``cache/`` 下的文件夹复制到 ``softwares/``，返回目标路径。"""
        target = install_tools.push(folder, self.cache_dir, self.package_root / "softwares")
        return str(target)

    def copy(self, source_name: Any, dest_rel: Any) -> str:
        """把 ``cache/`` 下的文件或文件夹复制到 ``softwares/<dest_rel>``。"""
        target = install_tools.copy(
            source_name, dest_rel, self.cache_dir, self.package_root / "softwares"
        )
        return str(target)

    def runshell(self, command: Any) -> int:
        """在 ``cache/`` 里执行一条 shell 命令。"""
        return install_tools.run_shell(lua_sequence(command), self.cache_dir)

    def packer(self, system: Any) -> None:
        """把 ``softwares/<system>`` 里的内容复制到 ``software``。"""
        name = str(system).strip()
        if not name:
            raise InstallError("packer() 需要系统名参数")
        source = self.package_root / "softwares" / name
        target = self.package_root / "software"
        if not source.exists():
            raise InstallError(f"packer({name!r}) 找不到目录: {source}")
        target.mkdir(parents=True, exist_ok=True)
        try:
            if source.is_dir():
                shutil.copytree(source, target, dirs_exist_ok=True)
            else:
                shutil.copy2(source, target / source.name)
        except OSError as exc:
            raise InstallError(f"packer({name!r}) 复制失败: {exc}") from exc

    def dkrun(self, recipe: Any) -> None:
        """用内置 devkit 执行包根目录下的配方文件。"""
        name = str(recipe).strip()
        if not name:
            raise InstallError("dkrun() 需要配方文件名")
        print(f"正在执行{name}", flush=True)
        try:
            returncode = run_recipe(self.package_root, name)
        except CherryError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise InstallError(f"执行配方 {name} 失败: {exc}") from exc
        if returncode != 0:
            raise InstallError(f"配方 {name} 执行失败（退出码 {returncode}）")
        print()
        print("配方执行完毕")
        print()

    def install(self) -> None:
        """把当前包根目录安装进 store。"""
        if self.installed:
            raise InstallError("install() 已经调用过了")
        software = self.package_root / "software"
        if not software.is_dir():
            raise InstallError("install() 之前必须先调用 packer() 生成 software 目录")

        _check_duplicates(self.paths, self.manifest)

        target = self.paths.store / self.manifest.author / self.manifest.name / self.manifest.version
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.parent / f".{target.name}.tmp-{uuid.uuid4().hex}"

        print("设置软件结构中")
        try:
            temp.mkdir()
            # 只复制包根目录下的文件，额外目录一律丢弃；software/ 是唯一例外。
            for entry in self.package_root.iterdir():
                if entry.name == "software" or not entry.is_file():
                    continue
                shutil.copy2(entry, temp / entry.name)
            shutil.copytree(software, temp / "software")
            if target.exists():
                raise InstallError(f"安装目标已经存在: {target}")
            temp.rename(target)
        except Exception:
            shutil.rmtree(temp, ignore_errors=True)
            raise

        self.installed = True
        self.installed_path = target


def _check_duplicates(paths: CherryPaths, manifest: Manifest) -> None:
    for package in installed_packages(paths):
        if package.author.lower() != manifest.author.lower():
            continue
        if package.name.lower() != manifest.name.lower():
            continue
        if package.version == manifest.version:
            raise InstallError(
                f"同一个 author@name 下版本号已存在: {manifest.full_name}"
            )
        existing = package.manifest
        if existing is not None and existing.vcode == manifest.vcode:
            raise InstallError(
                f"同一个 author@name 下 vcode 已存在: {manifest.vcode} "
                f"({package.full_name} 与 {manifest.version})"
            )


def ask_yes_no(prompt: str, *, yes: bool = False, no: bool = False) -> bool:
    """交互式询问 y/n；``yes`` / ``no`` 用于非交互式场景。"""
    if yes:
        return True
    if no:
        return False
    try:
        answer = input(prompt)
    except EOFError:
        print()
        return False
    return answer.strip().lower() in {"y", "yes"}


def _show_header(manifest: Manifest, readme: str | None) -> None:
    print(manifest.desc)
    print("----------")
    if readme is not None:
        print(readme)
    print()


def extract_archive(archive: PackageArchive, paths: CherryPaths) -> Path:
    """把软件包解压到 ``cache/<sha256>@<时间戳>``，返回包根目录。"""
    paths.ensure_cache()
    cache_dir = paths.cache / f"{archive.sha256}@{time.time_ns()}"
    cache_dir.mkdir(parents=True, exist_ok=False)
    try:
        return archive.extract_to(cache_dir)
    except Exception:
        shutil.rmtree(cache_dir, ignore_errors=True)
        raise


def run_recipe(package_root: Path, recipe: str) -> int:
    """在包根目录运行内置 devkit 的 ``build``，返回它的退出码。"""
    path = root_file(package_root, recipe)
    if path is None:
        raise InstallError(
            f"找不到配方文件（只支持与 manifest.json 同目录的文件）: {recipe}"
        )
    with pushd(package_root):
        return dkb.devkit(["build", path.name])


def install_package(
    package_path: Path | str,
    paths: CherryPaths,
    *,
    yes: bool = False,
    no: bool = False,
) -> Path | None:
    """安装一个软件包；用户取消时返回 None。"""
    archive = PackageArchive(package_path)
    manifest = archive.manifest

    _show_header(manifest, archive.readme_text())
    if not ask_yes_no("是否继续安装(y/n)", yes=yes, no=no):
        print("已取消安装")
        return None

    license_text = archive.license_text() or "No License"
    print()
    print(license_text)
    print()
    if not ask_yes_no("是否同意许可(y/n)", yes=yes, no=no):
        print("已取消安装")
        return None
    print()

    package_root = extract_archive(archive, paths)

    script = package_root / "install.lua"
    if not script.is_file():
        raise InstallError(f"软件包里没有 install.lua: {package_root}")

    # 软件包里就算自带 software/ 也不可信，install.lua 必须通过 packer() 重新生成。
    software = package_root / "software"
    if software.exists():
        shutil.rmtree(software, ignore_errors=True)

    print("执行install.lua")
    context = InstallContext(package_root=package_root, manifest=manifest, paths=paths)
    namespace = dkb.expression_namespace(None, dkb.system(), None)
    try:
        run_script(
            script,
            namespace=namespace,
            globals_={
                "dkrun": context.dkrun,
                "dl": context.dl,
                "unzip": context.unzip,
                "push": context.push,
                "copy": context.copy,
                "runshell": context.runshell,
                "packer": context.packer,
                "install": context.install,
            },
        )
    except CherryError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise InstallError(f"install.lua 执行失败: {exc}") from exc

    if not context.installed or context.installed_path is None:
        raise InstallError("install.lua 没有调用 install()，安装未完成")

    print()
    print("软件安装成功")
    return context.installed_path
