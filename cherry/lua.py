"""Lua 包脚本（install.lua / env.lua / chconfig.lua）的执行封装。

cherry 的包脚本是标准 Lua，由 :mod:`lupa` 执行。每个脚本都会拿到一个
``pyeval(expression)``，用来求值 Python 表达式；除此之外，不同脚本会注入
不同的专属函数（见 installer / env / config 模块）。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from .errors import CherryError
from .refs import parse_packname
from .util import read_text


def _require_lupa():
    try:
        import lupa
    except ImportError as exc:  # pragma: no cover - 依赖缺失时给出清晰提示
        raise CherryError("cherry 需要 lupa 才能执行 Lua 包脚本，请先安装：pip install lupa") from exc
    return lupa


def lua_to_python(value: Any, depth: int = 0) -> Any:
    """把 LuaTable 递归转换成 Python 字典；其它值原样返回。"""
    if depth > 32:
        return value
    if type(value).__module__.startswith("lupa") and hasattr(value, "items"):
        result: dict[str, Any] = {}
        for key, item in value.items():
            result[str(key)] = lua_to_python(item, depth + 1)
        return result
    return value


def table_to_dict(table: Any) -> dict[str, Any]:
    """把传入的 Lua 表转换成 Python 字典（非表返回空字典）。"""
    if table is None:
        return {}
    converted = lua_to_python(table)
    return converted if isinstance(converted, dict) else {}


def lua_sequence(value: Any) -> list[Any]:
    """把 Lua 数组转换成 Python 列表；字符串/字节串当作单元素列表。"""
    if value is None:
        return []
    if isinstance(value, (str, bytes)):
        return [value]
    if type(value).__module__.startswith("lupa") and hasattr(value, "values"):
        return [lua_to_python(item) for item in value.values()]
    if isinstance(value, (list, tuple)):
        return [lua_to_python(item) for item in value]
    return [value]


def env_value_to_str(value: Any) -> str:
    """把 Lua 值转换成环境变量字符串。"""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, bytes):
        try:
            return value.decode("utf-8")
        except UnicodeDecodeError:
            return value.decode("utf-8", errors="replace")
    return str(value)


def _lua_print(*args: Any) -> None:
    """用 Python 的 print 代替 Lua 内置 print，方便统一编码与测试捕获。"""
    print("\t".join(str(lua_to_python(arg)) for arg in args))


def run_script(
    path: Path,
    *,
    namespace: dict[str, Any] | None = None,
    globals_: dict[str, Callable[..., Any]] | None = None,
) -> None:
    """执行一个 Lua 脚本。

    ``namespace`` 是 ``pyeval`` 使用的 Python 命名空间；``globals_`` 是额外注入
    的 Lua 全局函数。
    """
    lupa = _require_lupa()
    if not path.is_file():
        raise CherryError(f"找不到 Lua 脚本: {path}")

    runtime = lupa.LuaRuntime(unpack_returned_tuples=True)
    globals_table = runtime.globals()
    globals_table.print = _lua_print

    py_namespace = dict(namespace or {})
    if "__builtins__" not in py_namespace:
        import builtins

        py_namespace["__builtins__"] = builtins

    def pyeval(expression: Any) -> Any:
        expr = str(expression)
        return eval(expr, py_namespace, py_namespace)  # noqa: S307 - 包脚本本就允许 Python 表达式

    def packname(value: Any) -> Any:
        ref = parse_packname(value)
        table = runtime.table()
        table["name"] = ref.name
        table["author"] = ref.author
        if ref.version is not None:
            table["version"] = ref.version
        return table

    globals_table.pyeval = pyeval
    globals_table.packname = packname
    for key, value in (globals_ or {}).items():
        setattr(globals_table, key, value)

    source = read_text(path)
    try:
        runtime.execute(source, name=str(path))
    except lupa.LuaError as exc:
        raise CherryError(f"Lua 脚本执行失败: {path}\n{exc}") from exc
    except CherryError:
        raise
    except BaseException as exc:  # noqa: BLE001 - Lua 回调里的 Python 异常统一转成 cherry 错误
        raise CherryError(f"Lua 脚本执行失败: {path}\n{exc}") from exc
