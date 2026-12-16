"""``env.lua`` 的执行：获取环境变量与主程序。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import CherryError, EnvError
from .expr import system, system_expr_namespace
from .lua import env_value_to_str, run_script, table_to_dict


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
    ``main`` 记录主程序相对 ``software`` 的路径。``no_env`` 只丢弃环境变量，
    ``main`` 仍会保留。``force_isolated`` 可强制把所有环境配置按 ``areaconfig``
    或 ``envconfig`` 的方式处理，用于命令行覆盖。
    """
    package_path = Path(package_path)
    script = package_path / "env.lua"
    if not script.is_file():
        return EnvInfo()

    software_dir = str((package_path / "software").resolve())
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
