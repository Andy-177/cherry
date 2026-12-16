"""Cherry 自带的表达式求值（从原 devkit 逻辑移植，轻量实现）。

提供 `?!{{...}}` 表达式在 Lua/配置脚本里求值的基础能力：可使用 `get_system_info()`、
`get_recipe_path()`、`get_recipe_name()`、`get_workdir_path()`、`get_workdir_name()`。
"""

from __future__ import annotations

import builtins
import platform
import sys
import traceback
from pathlib import Path
from typing import Any, Callable

from .errors import CherryError


class ExprError(CherryError):
    """表达式求值失败。"""


_OS_NAMES = {
    "win32": "win",
    "cygwin": "win",
    "msys": "win",
    "darwin": "macos",
}

_ARCH_NAMES = {
    "amd64": "amd64",
    "x86_64": "amd64",
    "x64": "amd64",
    "arm64": "arm64",
    "aarch64": "arm64",
    "x86": "x86",
    "i386": "x86",
    "i686": "x86",
}


def _os_name() -> str:
    plat = sys.platform
    if plat in _OS_NAMES:
        return _OS_NAMES[plat]
    if plat.startswith("linux"):
        return "linux"
    return plat


def _arch_name() -> str:
    machine = platform.machine().lower()
    return _ARCH_NAMES.get(machine, machine or "unknown")


def system() -> str:
    """返回形如 ``win_amd64`` 的系统标识。"""
    return f"{_os_name()}_{_arch_name()}"


_EXPRESSION_START = "?!{{"


def _iter_expressions(text: str):
    index = 0
    length = len(text)
    while index < length:
        start = text.find(_EXPRESSION_START, index)
        if start < 0:
            return
        pos = start + len(_EXPRESSION_START)
        depth = 2
        quote: str | None = None
        triple = False
        escape = False
        matched = False
        while pos < length:
            char = text[pos]
            if quote is not None:
                if escape:
                    escape = False
                elif char == "\\":
                    escape = True
                elif triple:
                    if text.startswith(quote * 3, pos):
                        pos += 3
                        quote = None
                        triple = False
                        continue
                elif char == quote:
                    quote = None
            else:
                if char in ("'", '"'):
                    quote = char
                    if text.startswith(char * 3, pos):
                        triple = True
                        pos += 3
                        continue
                elif char == "{":
                    depth += 1
                elif char == "}":
                    depth -= 1
                    if depth == 0:
                        if text[pos - 1] != "}":
                            return
                        expr = text[start + len(_EXPRESSION_START) : pos - 1]
                        end = pos + 1
                        if expr.strip():
                            yield start, end, expr
                        index = end
                        matched = True
                        break
            pos += 1
        if not matched:
            return


def _get_workdir_path(workdir: Path | None) -> tuple[Callable[[], str], Callable[[], str]]:
    def get_workdir_path() -> str:
        if workdir is None:
            raise ExprError("表达式内 get_workdir_path() 无法使用：当前无工作区上下文")
        return str(workdir.resolve())

    def get_workdir_name() -> str:
        if workdir is None:
            raise ExprError("表达式内 get_workdir_name() 无法使用：当前无工作区上下文")
        return workdir.resolve().name

    return get_workdir_path, get_workdir_name


def _get_recipe_path(recipe_path: Path | None) -> tuple[Callable[[], str], Callable[[], str]]:
    def get_recipe_path() -> str:
        if recipe_path is None:
            raise ExprError("表达式内 get_recipe_path() 无法使用：当前无配方上下文")
        return str(recipe_path.parent.resolve())

    def get_recipe_name() -> str:
        if recipe_path is None:
            raise ExprError("表达式内 get_recipe_name() 无法使用：当前无配方上下文")
        return recipe_path.name

    return get_recipe_path, get_recipe_name


def _get_system_info(system_value: str | None) -> Callable[[], str]:
    def get_system_info() -> str:
        return system_value if system_value is not None else system()

    return get_system_info


def get_builtin_namespace(
    recipe_path: Path | None = None,
    system_value: str | None = None,
    workdir: Path | None = None,
) -> dict[str, Any]:
    get_recipe_path_fn, get_recipe_name_fn = _get_recipe_path(recipe_path)
    get_workdir_path_fn, get_workdir_name_fn = _get_workdir_path(workdir)
    return {
        "get_recipe_path": get_recipe_path_fn,
        "get_recipe_name": get_recipe_name_fn,
        "get_workdir_path": get_workdir_path_fn,
        "get_workdir_name": get_workdir_name_fn,
        "get_system_info": _get_system_info(system_value),
        "__builtins__": builtins,
    }


def system_expr_namespace() -> dict[str, Any]:
    return get_builtin_namespace(None, system(), None)