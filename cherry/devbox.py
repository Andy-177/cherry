"""``cherry devbox``：解包软件包并直接执行它的 devkit 配方。"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

from . import dkb
from .config import CherryPaths
from .errors import CherryError
from .installer import extract_archive
from .package import PackageArchive
from .util import pushd, root_file


def _split_package(args: Sequence[str]) -> tuple[list[str], Path]:
    indexes = [
        index
        for index, arg in enumerate(args)
        if Path(arg).suffix.lower() in {".zip", ".chy"}
    ]
    if not indexes:
        raise CherryError("devbox 需要指定一个 .zip 或 .chy 软件包")
    if len(indexes) > 1:
        raise CherryError("devbox 只能处理一个软件包")
    index = indexes[0]
    package = Path(args[index])
    rest = [arg for i, arg in enumerate(args) if i != index]
    return rest, package


def _extract_recipe_option(args: Sequence[str]) -> tuple[list[str], str]:
    """从参数里取出 ``--recipe``，其余原样留给 devkit。"""
    rest: list[str] = []
    recipe = "recipe.json"
    index = 0
    while index < len(args):
        arg = args[index]
        if arg == "--recipe":
            if index + 1 >= len(args):
                raise CherryError("--recipe 需要一个配方文件名")
            recipe = args[index + 1]
            index += 2
            continue
        if arg.startswith("--recipe="):
            recipe = arg.split("=", 1)[1]
            index += 1
            continue
        rest.append(arg)
        index += 1
    return rest, recipe


def devbox(args: Sequence[str], paths: CherryPaths) -> int:
    """执行 ``devbox`` 子命令，返回 devkit 的退出码。"""
    rest, package_path = _split_package(list(args))
    if rest and rest[0] == "--":
        rest = rest[1:]
    rest, recipe_name = _extract_recipe_option(rest)
    if not recipe_name.strip():
        raise CherryError("配方文件名不能为空")

    archive = PackageArchive(package_path)

    command = rest[0] if rest else "build"
    options = rest[1:] if rest else []

    if command == "system":
        return dkb.devkit([command, *options])

    package_root = extract_archive(archive, paths)
    recipe = root_file(package_root, recipe_name)
    if recipe is None:
        print("该软件包没有配方")
        return 1
    devkit_args = [command, recipe.name, *options]
    with pushd(package_root):
        return dkb.devkit(devkit_args)
