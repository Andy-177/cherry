"""``env.lua`` 的执行：获取环境变量与主程序。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import dkb
from .errors import CherryError, EnvError
from .lua import env_value_to_str, run_script, table_to_dict


@dataclass
class EnvInfo:
    """一个软件包的运行环境。"""

    env: dict[str, str] = field(default_factory=dict)
    main: str | None = None
    configured: bool = False


def load_env(package_path: Path, *, no_env: bool = False) -> EnvInfo:
    """执行软件包根目录下的 ``env.lua``。

    ``envconfig`` 收到的键值对会转换成字符串环境变量；``main`` 记录主程序
    相对 ``software`` 的路径。``no_env`` 只丢弃环境变量，``main`` 仍会保留。
    """
    package_path = Path(package_path)
    script = package_path / "env.lua"
    if not script.is_file():
        return EnvInfo()

    software_dir = str((package_path / "software").resolve())
    env: dict[str, str] = {}
    main_holder: dict[str, str] = {}
    configured: list[bool] = []

    def envconfig(table: Any) -> None:
        configured.append(True)
        for key, value in table_to_dict(table).items():
            env[str(key)] = env_value_to_str(value)

    def set_main(value: Any) -> None:
        text = "" if value is None else str(value).strip()
        if text:
            main_holder["main"] = text

    def software() -> str:
        return software_dir

    namespace = dkb.expression_namespace(None, dkb.system(), None)
    namespace["software"] = software

    try:
        run_script(
            script,
            namespace=namespace,
            globals_={
                "software": software,
                "envconfig": envconfig,
                "main": set_main,
            },
        )
    except CherryError as exc:
        raise EnvError(str(exc)) from exc

    is_configured = bool(configured)
    return EnvInfo(
        env={} if no_env else dict(env),
        main=main_holder.get("main"),
        configured=is_configured and not no_env,
    )
