"""``devkit/devkit`` -> ``cherry/devkit`` 同步器。

cherry 是 devkit 的超集，但 devkit 本体仍保持独立。这个脚本把 devkit 的源码
复制进 cherry 包内，作为 cherry 内置的 devkit 使用；同时生成一个包入口，让
``import devkit`` 优先命中 cherry 自带的这一份。

源码目录不存在但目标已经有内容时（sdists / 已经同步过的场景）跳过复制，
只重写入口文件。
"""

from __future__ import annotations

import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
#: devkit 本体源码目录
SOURCE = HERE / "devkit" / "devkit"
#: cherry 内置的 devkit 目录
TARGET = HERE / "cherry" / "devkit"

_INIT_TEMPLATE = '''"""cherry 内置的 devkit 包入口。

本文件由仓库根目录的 sync_devkit.py 生成，不属于 devkit 本体。
"""

from __future__ import annotations

import sys
import types

# 没装 loguru 时降级为零依赖 logger（与 devkit/cli.py 的垫片一致）
try:  # pragma: no cover
    from loguru import logger as _logger  # noqa: F401
except Exception:
    import logging as _logging

    class _ShimLogger:
        _LEVELS = ("TRACE", "DEBUG", "INFO", "SUCCESS", "WARNING", "ERROR", "CRITICAL")

        def __init__(self) -> None:
            self._log = _logging.getLogger("devkit")
            if not self._log.handlers:
                _h = _logging.StreamHandler(sys.stderr)
                _h.setFormatter(
                    _logging.Formatter("%(asctime)s | %(levelname)-8s | %(message)s", "%H:%M:%S")
                )
                self._log.addHandler(_h)
                self._log.setLevel(_logging.INFO)

        def remove(self, *a, **k) -> None:
            self._log.handlers.clear()

        def add(
            self,
            sink=None,
            level: str = "INFO",
            format: str = "",
            colorize: bool = True,
            backtrace: bool = False,
            diagnose: bool = False,
            **k,
        ) -> int:
            self._log.setLevel(getattr(_logging, str(level).upper(), _logging.INFO))
            return 0

        def opt(self, *a, **k):
            return self

        def bind(self, *a, **k):
            return self

        def _emit(self, level: str, message: str, *args, **kwargs) -> None:
            msg = str(message)
            if kwargs or args:
                try:
                    msg = msg.format(*args, **kwargs)
                except Exception:
                    pass
            self._log.log(getattr(_logging, level, _logging.INFO), msg)

        def __getattr__(self, name: str):
            if name.upper() in self._LEVELS:
                lvl = name.upper()

                def _w(message, *a, **k) -> None:
                    self._emit(lvl, message, *a, **k)

                return _w
            raise AttributeError(name)

    _mod = types.ModuleType("loguru")
    _mod.logger = _ShimLogger()
    sys.modules.setdefault("loguru", _mod)

from ._version import __version__

__all__ = ["__version__"]
'''

_MAIN_TEMPLATE = '''"""``python -m devkit`` 入口（cherry 内置副本）。"""

from __future__ import annotations

import sys

from devkit.cli import main

if __name__ == "__main__":
    sys.exit(main())
'''


def sync() -> Path:
    """执行同步并返回 ``cherry/devkit`` 路径。"""
    if SOURCE.is_dir() and any(SOURCE.glob("*.py")):
        TARGET.mkdir(parents=True, exist_ok=True)
        for old in TARGET.glob("*.py"):
            old.unlink()
        for source_file in sorted(SOURCE.glob("*.py")):
            shutil.copy2(source_file, TARGET / source_file.name)
    elif not any(TARGET.glob("*.py")):
        raise SystemExit(f"devkit 源码目录不存在且无现成副本: {SOURCE}")

    (TARGET / "__init__.py").write_text(_INIT_TEMPLATE, encoding="utf-8")
    (TARGET / "__main__.py").write_text(_MAIN_TEMPLATE, encoding="utf-8")
    return TARGET


if __name__ == "__main__":
    target = sync()
    print(f"已同步 devkit -> {target}")
