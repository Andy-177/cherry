"""cherry 内置的 devkit 包入口。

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
