"""软件包的执行：``run`` / ``exec`` / ``shell``。"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Sequence

from .env import EnvInfo, load_env
from .envmanager import EnvManager
from .errors import StoreError
from .store import InstalledPackage


def _package_env(
    package: InstalledPackage,
    no_env: bool,
    force_isolated: bool | None = None,
    envmanager: EnvManager | None = None,
) -> tuple[EnvInfo, dict[str, str] | None]:
    info = load_env(
        package.path,
        no_env=no_env,
        force_isolated=force_isolated,
    )
    manager = envmanager if envmanager is not None else EnvManager()
    env = manager.resolve(
        author=package.author,
        name=package.name,
        version=package.version,
        package_env=info.env,
        isolated=info.isolated,
        configured=info.configured,
    )
    return info, env


def _software_dir(package: InstalledPackage) -> Path:
    software = package.software
    if not software.is_dir():
        raise StoreError(f"软件包 {package.full_name} 缺少 software 目录: {software}")
    return software


def _program_path(package: InstalledPackage, program: str) -> Path:
    software = _software_dir(package)
    candidate = Path(program).expanduser()
    if not candidate.is_absolute():
        candidate = software / candidate
    if not candidate.exists():
        raise StoreError(f"程序不存在: {candidate}")
    return candidate


def _exit_code(returncode: int) -> int:
    return returncode if returncode >= 0 else 128 - returncode


def _run_program(
    package: InstalledPackage,
    program: Path,
    args: Sequence[str],
    *,
    env: dict[str, str] | None,
) -> int:
    software = _software_dir(package)
    try:
        completed = subprocess.run(
            [str(program), *args],
            cwd=str(software),
            env=env,
        )
    except OSError as exc:
        raise StoreError(f"无法执行 {program}: {exc}") from exc
    return _exit_code(completed.returncode)


def run(
    package: InstalledPackage,
    args: Sequence[str],
    *,
    no_env: bool = False,
    force_isolated: bool | None = None,
    envmanager: EnvManager | None = None,
) -> int:
    """执行 ``env.lua`` 里用 main 声明的主程序。"""
    info, env = _package_env(package, no_env, force_isolated, envmanager)
    if not info.main:
        raise StoreError(f"软件包 {package.full_name} 没有在 env.lua 里设置主程序")
    program = _program_path(package, info.main)
    return _run_program(package, program, args, env=env)


def exec_program(
    package: InstalledPackage,
    program: str,
    args: Sequence[str],
    *,
    no_env: bool = False,
    force_isolated: bool | None = None,
    envmanager: EnvManager | None = None,
) -> int:
    """执行 ``software`` 下的指定程序。"""
    path = _program_path(package, program)
    _, env = _package_env(package, no_env, force_isolated, envmanager)
    return _run_program(package, path, args, env=env)


def shell(
    package: InstalledPackage,
    command: Sequence[str],
    *,
    no_env: bool = False,
    force_isolated: bool | None = None,
    envmanager: EnvManager | None = None,
) -> int:
    """在软件包的 ``software`` 目录里执行一条 shell 命令。"""
    if not command:
        raise StoreError("shell 命令不能为空")
    _, env = _package_env(package, no_env, force_isolated, envmanager)
    software = _software_dir(package)
    text = " ".join(str(part) for part in command)
    try:
        completed = subprocess.run(text, shell=True, cwd=str(software), env=env)
    except OSError as exc:
        raise StoreError(f"无法执行 shell 命令 {text!r}: {exc}") from exc
    return _exit_code(completed.returncode)
