"""``env.lua`` 的执行：获取环境变量、主程序，并提供启动辅助函数。

脚本可调用 ``runshell(command[, cwd])`` 在包的 ``software/`` 目录里执行 shell
命令；不传 ``cwd`` 时工作目录就是该软件的 ``software/``，传 ``cwd`` 时只能是
``software/`` 下的相对路径。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import CherryError, EnvError, InstallError, PackageError
from .expr import system, system_expr_namespace
from .install_tools import run_shell
from .lua import env_value_to_str, lua_sequence, run_script, table_to_dict
from .util import safe_join


def _resolve_cwd(value: Any, software_path: Path) -> Path:
    """把 ``runshell`` 的 cwd 解析成 ``software/`` 内的相对路径。"""
    try:
        text = os.fspath(value)
    except TypeError:
        text = str(value)
    try:
        return safe_join(software_path, text)
    except PackageError as exc:
        raise EnvError(f"runshell() 的 cwd 只能是 software/ 下的相对路径: {text!r}") from exc


@dataclass
class EnvInfo:
    """一个软件包的运行环境。"""

    env: dict[str, str] = field(default_factory=dict)
    main: str | None = None
    configured: bool = False
    isolated: bool = False


def load_env(
    package_path: Path,
    *,
    no_env: bool = False,
    force_isolated: bool | None = None,
) -> EnvInfo:
    """执行软件包根目录下的 ``env.lua``。

    ``envconfig`` / ``areaconfig`` 收到的键值对会转换成字符串环境变量；
    ``envconfig`` 在系统环境上叠加，``areaconfig`` 会完全替换系统环境；
    ``main`` 记录主程序相对 ``software`` 的路径。``runshell(command)`` 在包的
    ``software/`` 目录里执行一条 shell 命令，便于做启动前的准备；失败会中断运行。
    ``no_env`` 只丢弃环境变量，``main`` 仍会保留。``force_isolated`` 可强制把所有
    环境配置按 ``areaconfig`` 或 ``envconfig`` 的方式处理，用于命令行覆盖。
    """
    package_path = Path(package_path)
    script = package_path / "env.lua"
    if not script.is_file():
        return EnvInfo()

    software_path = (package_path / "software").resolve()
    software_dir = str(software_path)
    env: dict[str, str] = {}
    main_holder: dict[str, str] = {}
    configured: list[bool] = []
    isolated = [False]

    def _configure(table: Any, *, isolate: bool) -> None:
        configured.append(True)
        isolated[0] = isolate
        for key, value in table_to_dict(table).items():
            env[str(key)] = env_value_to_str(value)

    def envconfig(table: Any) -> None:
        _configure(table, isolate=False)

    def areaconfig(table: Any) -> None:
        _configure(table, isolate=True)

    def set_main(value: Any) -> None:
        text = "" if value is None else str(value).strip()
        if text:
            main_holder["main"] = text

    def software() -> str:
        return software_dir

    def runshell(command: Any, cwd: Any = None) -> int:
        """在 ``software/`` 里执行 shell 命令；``cwd`` 只能是 software 下的相对路径。"""
        target = software_path if cwd is None else _resolve_cwd(cwd, software_path)
        try:
            return run_shell(lua_sequence(command), target)
        except InstallError as exc:
            raise EnvError(str(exc)) from exc

    namespace = system_expr_namespace()
    namespace["software"] = software

    try:
        run_script(
            script,
            namespace=namespace,
            globals_={
                "software": software,
                "envconfig": envconfig,
                "areaconfig": areaconfig,
                "main": set_main,
                "runshell": runshell,
            },
        )
    except CherryError as exc:
        raise EnvError(str(exc)) from exc

    is_configured = bool(configured)
    is_isolated = isolated[0] if force_isolated is None else force_isolated
    return EnvInfo(
        env={} if no_env else dict(env),
        main=main_holder.get("main"),
        configured=is_configured and not no_env,
        isolated=is_isolated and not no_env,
    )
