"""cherry 命令行入口。

用法::

    cherry install example.zip
    cherry run example
    cherry run example --help            # --help 作为软件包参数传给主程序
    cherry run --force-area example      # 强制按 areaconfig 的隔离模式运行
    cherry run --force-env example       # 强制按 envconfig 的叠加模式运行
    cherry shell example echo hello
    cherry sh example dir
    cherry exec example bin/tool.exe --version
    cherry list
    cherry list search example
    cherry info example --readme
    cherry cat example.zip --license
    cherry uninstall example
    cherry clean
    cherry devkit build recipe.json      # 直接使用内置 devkit
    cherry devbox build example.zip      # 解包后执行包里的 devkit 配方
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence

# 允许 `python cherry/cli.py ...` 以裸脚本方式运行：把仓库根加入 sys.path 后
# 重新以包的形式导入本文件，后续就可以正常使用相对导入。
def _bootstrap_as_package() -> None:
    if __name__ == "__main__" and __package__ in (None, ""):
        root = str(Path(__file__).resolve().parent.parent)
        if root not in sys.path:
            sys.path.insert(0, root)
        from cherry.cli import main as _main

        raise SystemExit(_main())


_bootstrap_as_package()

from . import dkb  # noqa: E402
from ._version import __version__  # noqa: E402
from .cache import clean_cache  # noqa: E402
from .config import load_paths  # noqa: E402
from .devbox import devbox  # noqa: E402
from .errors import CherryError, StoreError  # noqa: E402
from .execute import exec_program, run as run_package, shell as shell_package  # noqa: E402
from .installer import ask_yes_no, install_package  # noqa: E402
from .manifest import Manifest  # noqa: E402
from .package import PackageArchive  # noqa: E402
from .store import (  # noqa: E402
    parse_ref,
    resolve_many,
    resolve_one,
    search_packages,
    uninstall,
)
from .util import read_text, root_file  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cherry",
        description="devkit 的超集：cherry 软件包管理器",
    )
    parser.add_argument("--version", action="version", version=f"cherry {__version__}")
    subparsers = parser.add_subparsers(dest="command")

    devkit = subparsers.add_parser(
        "devkit",
        add_help=False,
        help="直接执行内置 devkit 命令",
        description="直接执行内置 devkit 命令（其它参数原样传给 devkit）",
    )
    devkit.add_argument("devkit_args", nargs=argparse.REMAINDER)

    devbox = subparsers.add_parser(
        "devbox",
        add_help=False,
        help="解包软件包并执行根目录配方（默认 recipe.json）",
        description=(
            "解包软件包并执行根目录配方（默认 recipe.json），"
            "例如 cherry devbox build example.zip --recipe custom.json"
        ),
    )
    devbox.add_argument("devbox_args", nargs=argparse.REMAINDER)

    install = subparsers.add_parser("install", help="安装软件包（.zip / .chy）")
    install.add_argument("package", help="软件包文件")
    install.add_argument("-y", "--yes", action="store_true", help="自动确认安装与许可")
    install.add_argument("-n", "--no", action="store_true", help="自动取消安装与许可")

    run = subparsers.add_parser("run", add_help=False, help="运行软件包的主程序")
    run.add_argument("package", help="软件包（支持 作者名@软件名:版本号）")
    run.add_argument("args", nargs=argparse.REMAINDER, help="传给主程序的参数")

    shell = subparsers.add_parser(
        "shell", aliases=["sh"], add_help=False, help="在软件包环境中执行 shell 命令"
    )
    shell.add_argument("package", help="软件包")
    shell.add_argument("shell_command", nargs=argparse.REMAINDER, help="shell 命令")

    execute = subparsers.add_parser("exec", add_help=False, help="执行 software 下的程序")
    execute.add_argument("package", help="软件包")
    execute.add_argument("program", help="程序相对于 software 的路径")
    execute.add_argument("args", nargs=argparse.REMAINDER, help="传给程序的参数")

    uninstall_parser = subparsers.add_parser("uninstall", help="卸载软件包")
    uninstall_parser.add_argument("package", help="软件包")
    uninstall_parser.add_argument("-y", "--yes", action="store_true", help="自动确认卸载")
    uninstall_parser.add_argument("-n", "--no", action="store_true", help="自动取消卸载")

    subparsers.add_parser("clean", help="删除 cache 中的所有缓存软件包")

    list_parser = subparsers.add_parser("list", help="列出或搜索已安装的软件包")
    list_parser.add_argument("terms", nargs="*", help="search [查询词]")
    list_parser.add_argument("-ninfo", "--no-info", action="store_true", help="不显示 desc")

    info = subparsers.add_parser("info", help="查看已安装软件包的信息")
    info.add_argument("package", help="软件包")
    info_group = info.add_mutually_exclusive_group()
    info_group.add_argument("--readme", action="store_true", help="只显示 readme")
    info_group.add_argument("--license", action="store_true", help="只显示许可证")

    cat = subparsers.add_parser("cat", help="查看未安装软件包的信息")
    cat.add_argument("package", help="软件包文件（.zip / .chy）")
    cat_group = cat.add_mutually_exclusive_group()
    cat_group.add_argument("--readme", action="store_true", help="只显示 readme")
    cat_group.add_argument("--license", action="store_true", help="只显示许可证")

    return parser


_ENV_COMMANDS = {"run", "shell", "sh", "exec"}


def _extract_env_flags(argv: list[str]) -> tuple[list[str], bool, bool | None]:
    """取出软件包之前的 cherry 环境选项。

    cherry 自己的选项必须写在软件包前面；软件包后面的 ``--no-env`` /
    ``--force-area`` / ``--force-env`` 会原样传给主程序或 shell 命令。

    返回 ``(剩余参数, no_env, force_isolated)``。``force_isolated`` 为 ``True``
    表示 ``--force-area``，``False`` 表示 ``--force-env``，``None`` 表示不强制。
    """
    filtered: list[str] = []
    no_env = False
    force_area = False
    force_env = False
    command: str | None = None
    locked = False

    def take(arg: str) -> bool:
        nonlocal no_env, force_area, force_env
        if arg in {"--no-env", "-nenv"}:
            no_env = True
            return True
        if arg in {"--force-area", "-area"}:
            force_area = True
            return True
        if arg in {"--force-env", "-env"}:
            force_env = True
            return True
        return False

    for arg in argv:
        if not locked and take(arg):
            continue
        filtered.append(arg)
        if locked:
            continue
        if command is None:
            if not arg.startswith("-"):
                command = arg
                if command not in _ENV_COMMANDS:
                    locked = True
        elif not arg.startswith("-"):
            # 子命令后的第一个位置参数就是软件包，后面的参数都属于软件包。
            locked = True

    if force_area and force_env:
        raise CherryError("--force-area 与 --force-env 不能同时使用")

    force_isolated: bool | None = None
    if force_area:
        force_isolated = True
    elif force_env:
        force_isolated = False
    return filtered, no_env, force_isolated


def _print_default_info(manifest: Manifest, readme: str | None) -> None:
    print(manifest.desc)
    print("----------")
    if readme is not None:
        print(readme)


def _print_info(
    manifest: Manifest,
    readme: str | None,
    license_text: str | None,
    *,
    only_readme: bool,
    only_license: bool,
) -> None:
    if only_readme:
        print(readme if readme is not None else "No Readme")
        return
    if only_license:
        print(license_text if license_text is not None else "No License")
        return
    _print_default_info(manifest, readme)


def _read_package_text(package_path: Path, filename: str | None) -> str | None:
    if filename is None:
        return None
    target = root_file(package_path, filename)
    if target is None:
        return None
    return read_text(target)


def _cmd_install(args: argparse.Namespace) -> int:
    paths = load_paths()
    paths.ensure_all()
    install_package(args.package, paths, yes=args.yes, no=args.no)
    return 0


def _cmd_uninstall(args: argparse.Namespace) -> int:
    paths = load_paths()
    ref = parse_ref(args.package)
    packages = resolve_many(paths, ref)
    if not ask_yes_no("将要卸载软件包，是否继续(y/n)", yes=args.yes, no=args.no):
        print("已取消卸载")
        return 0
    uninstall(paths, packages)
    print("卸载完成")
    return 0


def _cmd_clean() -> int:
    paths = load_paths()
    removed, failures = clean_cache(paths)
    if failures:
        for failure in failures:
            print(f"删除缓存失败: {failure}", file=sys.stderr)
        print(f"缓存清理未完成，已清理{removed}个缓存软件包", file=sys.stderr)
        return 1
    if removed:
        print(f"已清理{removed}个缓存软件包")
    else:
        print("没有缓存软件包")
    return 0


def _cmd_list(args: argparse.Namespace) -> int:
    paths = load_paths()
    terms = list(args.terms)
    query: str | None
    if terms and terms[0] == "search":
        query = " ".join(terms[1:]) if len(terms) > 1 else None
    elif terms:
        query = " ".join(terms)
    else:
        query = None

    for package in search_packages(paths, query):
        print(package.name)
        print(f"author: {package.author}")
        print(f"version: {package.version}")
        if not args.no_info and package.desc:
            print(package.desc)
        print()
    return 0


def _cmd_info(args: argparse.Namespace) -> int:
    paths = load_paths()
    ref = parse_ref(args.package)
    package = resolve_one(paths, ref)
    if package.manifest is None:
        raise StoreError(f"软件包 {package.full_name} 的 manifest.json 缺失或损坏")
    manifest = package.manifest
    readme = _read_package_text(package.path, manifest.readme)
    license_text = _read_package_text(package.path, manifest.license)
    _print_info(
        manifest,
        readme,
        license_text,
        only_readme=args.readme,
        only_license=args.license,
    )
    return 0


def _cmd_cat(args: argparse.Namespace) -> int:
    archive = PackageArchive(args.package)
    _print_info(
        archive.manifest,
        archive.readme_text(),
        archive.license_text(),
        only_readme=args.readme,
        only_license=args.license,
    )
    return 0


def _cmd_run(
    args: argparse.Namespace, *, no_env: bool, force_isolated: bool | None
) -> int:
    paths = load_paths()
    ref = parse_ref(args.package)
    package = resolve_one(paths, ref)
    return run_package(
        package,
        args.args,
        no_env=no_env,
        force_isolated=force_isolated,
        envmanager=paths.envmanager,
    )


def _cmd_exec(
    args: argparse.Namespace, *, no_env: bool, force_isolated: bool | None
) -> int:
    paths = load_paths()
    ref = parse_ref(args.package)
    package = resolve_one(paths, ref)
    return exec_program(
        package,
        args.program,
        args.args,
        no_env=no_env,
        force_isolated=force_isolated,
        envmanager=paths.envmanager,
    )


def _cmd_shell(
    args: argparse.Namespace, *, no_env: bool, force_isolated: bool | None
) -> int:
    paths = load_paths()
    ref = parse_ref(args.package)
    package = resolve_one(paths, ref)
    return shell_package(
        package,
        args.shell_command,
        no_env=no_env,
        force_isolated=force_isolated,
        envmanager=paths.envmanager,
    )


def _handle_error(action) -> int:
    try:
        return action()
    except CherryError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("已中断", file=sys.stderr)
        return 130


def main(argv: Sequence[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)

    # devkit / devbox 的参数必须原样透传（包括 --help、--no-env 等），不能被
    # argparse 当作 cherry 自己的选项，所以在解析前直接分发。
    if raw_argv and raw_argv[0] == "devkit":
        return _handle_error(lambda: dkb.devkit(raw_argv[1:]))
    if raw_argv and raw_argv[0] == "devbox":
        return _handle_error(lambda: devbox(raw_argv[1:], load_paths()))

    try:
        argv, no_env, force_isolated = _extract_env_flags(raw_argv)
    except CherryError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1

    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return 0

    def dispatch() -> int:
        if args.command == "install":
            return _cmd_install(args)
        if args.command == "uninstall":
            return _cmd_uninstall(args)
        if args.command == "clean":
            return _cmd_clean()
        if args.command == "list":
            return _cmd_list(args)
        if args.command == "info":
            return _cmd_info(args)
        if args.command == "cat":
            return _cmd_cat(args)
        if args.command == "run":
            return _cmd_run(args, no_env=no_env, force_isolated=force_isolated)
        if args.command in {"shell", "sh"}:
            return _cmd_shell(args, no_env=no_env, force_isolated=force_isolated)
        if args.command == "exec":
            return _cmd_exec(args, no_env=no_env, force_isolated=force_isolated)
        parser.print_help()
        return 0

    return _handle_error(dispatch)


if __name__ == "__main__":
    raise SystemExit(main())
