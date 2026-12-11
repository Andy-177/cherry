"""卸载脚本 ``uninstall.lua`` 的执行封装。

``uninstall.lua`` 可选，放在包根目录；安装后它会和其它根文件一起进入 store。
执行 ``cherry uninstall`` 时，cherry 会在删除版本目录**之前**运行它。

卸载脚本只注入两个函数：

* ``pyeval(expr)``：和其它包脚本相同，求值 Python 表达式；
* ``runshell(cwd, command)``：在 ``cwd`` 里执行一条 shell 命令。

注意 ``runshell`` 和 ``install.lua`` 里的不同：卸载脚本必须显式传入工作目录，
因为安装期的包内 ``cache/`` 此时已经不存在了。``cwd`` 可以是 ``pyeval`` 返回的
``pathlib.Path``，也可以是字符串；相对路径按包根目录解析。

命令退出码非 0、``cwd`` 不存在或脚本本身出错都会让卸载失败，版本目录不会被删除。
``runshell`` 执行前始终打印实际使用的工作目录和命令。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from . import dkb
from .errors import CherryError, InstallError, UninstallError
from .install_tools import run_shell
from .lua import lua_sequence, run_script


def run_uninstall_script(package_root: Path | str) -> bool:
    """执行包根目录下的 ``uninstall.lua``；没有这个文件时返回 False。"""
    root = Path(package_root)
    script = root / "uninstall.lua"
    if not script.is_file():
        return False

    print("执行uninstall.lua", flush=True)
    namespace = dkb.expression_namespace(None, dkb.system(), None)

    def runshell(cwd: Any = None, command: Any = None) -> int:
        if command is None:
            raise UninstallError(
                'runshell() 需要 cwd 和命令，例如 runshell(pyeval("..."), {"echo", "hello"})'
            )
        target = _resolve_cwd(cwd, root)
        try:
            return run_shell(lua_sequence(command), target)
        except InstallError as exc:
            raise UninstallError(str(exc)) from exc

    try:
        run_script(script, namespace=namespace, globals_={"runshell": runshell})
    except UninstallError:
        raise
    except CherryError as exc:
        raise UninstallError(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise UninstallError(f"uninstall.lua 执行失败: {exc}") from exc
    return True


def _resolve_cwd(value: Any, package_root: Path) -> Path:
    """把 ``runshell`` 的 cwd 参数解析成存在的绝对目录。"""
    if value is None:
        raise UninstallError(
            'runshell() 需要 cwd，例如 runshell(pyeval("..."), {"echo", "hello"})'
        )
    try:
        path = Path(os.fspath(value))
    except TypeError:
        path = Path(str(value))
    path = path.expanduser()
    if not path.is_absolute():
        path = package_root / path
    path = path.resolve()
    if not path.is_dir():
        raise UninstallError(f"runshell() 的 cwd 不存在或不是文件夹: {path}")
    return path
