"""cherry 的配置与目录布局。

默认在用户 HOME 下创建 ``chconfig.lua``，里面用 ``chconfig`` 交出配置表。
``cherry_path`` 表示 cherry 的根目录，默认是 ``~/cherry``：

.. code-block:: lua

    local config = {
        cherry_path = pyeval("__import__('pathlib').Path.home() / 'cherry'")
    }
    chconfig(config)

cherry 的所有运行产物都在这个根目录下：

* ``<cherry_path>/store``  已安装的软件包；
* ``<cherry_path>/cache``  安装时解包出来的临时内容。
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import dkb
from .envmanager import EnvManager
from .errors import CherryError
from .lua import run_script, table_to_dict

CONFIG_NAME = "chconfig.lua"

DEFAULT_CONFIG = """local config = {
    cherry_path = pyeval("__import__('pathlib').Path.home() / 'cherry'")
}
chconfig(config)
"""


@dataclass
class CherryPaths:
    """cherry 的配置路径与运行目录。"""

    config_file: Path
    root: Path
    envmanager: EnvManager = field(default_factory=EnvManager)

    @property
    def store(self) -> Path:
        return self.root / "store"

    @property
    def cache(self) -> Path:
        return self.root / "cache"

    def ensure_root(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)

    def ensure_store(self) -> None:
        self.store.mkdir(parents=True, exist_ok=True)

    def ensure_cache(self) -> None:
        self.cache.mkdir(parents=True, exist_ok=True)

    def ensure_all(self) -> None:
        self.ensure_root()
        self.ensure_store()
        self.ensure_cache()


def default_config_path() -> Path:
    """配置文件的默认位置（``~/chconfig.lua``）。"""
    override = os.environ.get("CHERRY_CONFIG")
    if override:
        return Path(override).expanduser()
    return Path.home() / CONFIG_NAME


def _default_root() -> Path:
    return Path.home() / "cherry"


def _coerce_root(value: Any, config_file: Path) -> Path:
    if value is None:
        return _default_root()
    if isinstance(value, Path):
        root = value
    else:
        root = Path(str(value))
    root = root.expanduser()
    if not root.is_absolute():
        root = (config_file.parent / root).resolve()
    return root


def load_paths(config_path: Path | str | None = None, *, create: bool = True) -> CherryPaths:
    """读取配置并返回 :class:`CherryPaths`。

    测试或脚本可以用环境变量 ``CHERRY_PATH`` 直接指定根目录；此时不会读取或
    创建 ``chconfig.lua``。``CHERRY_CONFIG`` 可以覆盖配置文件位置。
    """
    config_file = (
        Path(config_path).expanduser() if config_path is not None else default_config_path()
    )

    env_root = os.environ.get("CHERRY_PATH")
    if env_root:
        root = Path(env_root).expanduser()
        if not root.is_absolute():
            root = root.resolve()
        return CherryPaths(config_file=config_file, root=root)

    if not config_file.is_file():
        if not create:
            raise CherryError(f"找不到 cherry 配置文件: {config_file}")
        try:
            config_file.parent.mkdir(parents=True, exist_ok=True)
            config_file.write_text(DEFAULT_CONFIG, encoding="utf-8")
        except OSError as exc:
            raise CherryError(f"无法创建 cherry 配置文件 {config_file}: {exc}") from exc

    collected: dict[str, Any] = {}
    envmanager = EnvManager()

    def chconfig(table: Any) -> None:
        collected.update(table_to_dict(table))

    namespace = dkb.expression_namespace(None, dkb.system(), None)
    run_script(
        config_file,
        namespace=namespace,
        globals_={"chconfig": chconfig, "envmanager": envmanager},
    )
    root = _coerce_root(collected.get("cherry_path"), config_file)
    return CherryPaths(config_file=config_file, root=root, envmanager=envmanager)
