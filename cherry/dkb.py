"""Library-mode entry for devkit.
用法 / Usage::
    import dklib
    dklib.devkit(["build", "recipe.json"])
This module forwards commands to ``devkit.cli`` and blocks until the command
finishes, taking over the terminal for the duration of the call.
"""
from __future__ import annotations
from typing import Sequence
from devkit.cli import main as _cli_main

__all__ = ["devkit"]


def devkit(command: Sequence[str]) -> int:
    """执行一条 devkit 命令并返回退出码 / Run a devkit command and return exit code.
    ``command`` 只接受 argv 序列列表，例如 ``["build", "recipe.json"]``。
    The call blocks and takes over the terminal until execution completes.
    """
    argv = list(command)
    return _cli_main(argv)
