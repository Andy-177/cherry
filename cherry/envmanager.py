"""``chconfig.lua`` 的 ``envmanager``：按包名或全局管理运行环境。

``envmanager`` 只影响 cherry 启动的子进程，不会修改系统环境，也不会改写软件包
的 ``env.lua``。所有规则按配置脚本里的调用顺序依次生效。

两种层级：

* ``env`` / ``area``：针对某个 ``author@name[:version]``；
* ``global``：所有软件包共享的基础环境层。

两种动作：

* ``override``：把配置的环境变量叠加到原有环境上；
* ``cover``：丢弃原有的包环境（``global`` 时丢弃系统环境），只用配置的环境。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Mapping

from .errors import CherryError
from .lua import env_value_to_str, table_to_dict


@dataclass(frozen=True)
class PackageSelector:
    """``envmanager`` 的包选择器；``version`` 为空表示所有版本。"""

    name: str
    author: str
    version: str | None = None

    def matches(self, *, name: str, author: str, version: str) -> bool:
        return (
            self.name == name
            and self.author == author
            and (self.version is None or self.version == version)
        )


@dataclass(frozen=True)
class ManagerRule:
    """一条针对具体软件包的规则。"""

    selector: PackageSelector
    isolated: bool
    cover: bool
    env: dict[str, str]


def _parse_selector(table: Any) -> PackageSelector:
    data = table_to_dict(table)
    name = str(data.get("name") or "").strip()
    author = str(data.get("author") or "").strip()
    if not name or not author:
        raise CherryError("envmanager: 选择器必须包含非空的 name 和 author")
    raw_version = data.get("version")
    version = None if raw_version is None else str(raw_version).strip()
    return PackageSelector(name=name, author=author, version=version or None)


def _parse_env(table: Any) -> dict[str, str]:
    result: dict[str, str] = {}
    for key, value in table_to_dict(table).items():
        result[str(key)] = env_value_to_str(value)
    return result


class _PackageNamespace:
    """``envmanager.env`` / ``envmanager.area``。"""

    def __init__(self, manager: "EnvManager", *, isolated: bool) -> None:
        self._manager = manager
        self._isolated = isolated

    def override(self, selector: Any, env: Any) -> None:
        self._manager._add_rule(selector, isolated=self._isolated, cover=False, env=env)

    def cover(self, selector: Any, env: Any) -> None:
        self._manager._add_rule(selector, isolated=self._isolated, cover=True, env=env)


class _GlobalNamespace:
    """``envmanager.global``。"""

    def __init__(self, manager: "EnvManager") -> None:
        self._manager = manager

    def override(self, env: Any) -> None:
        self._manager._add_global(cover=False, env=env)

    def cover(self, env: Any) -> None:
        self._manager._add_global(cover=True, env=env)


class EnvManager:
    """收集并应用 ``chconfig.lua`` 里的环境管理规则。"""

    def __init__(self) -> None:
        self._rules: list[ManagerRule] = []
        self._global_ops: list[tuple[bool, dict[str, str]]] = []
        self.env = _PackageNamespace(self, isolated=False)
        self.area = _PackageNamespace(self, isolated=True)
        # ``global`` 是 Python 关键字，只能通过 setattr 暴露给 Lua。
        setattr(self, "global", _GlobalNamespace(self))

    @property
    def package_rules(self) -> tuple[ManagerRule, ...]:
        return tuple(self._rules)

    @property
    def global_ops(self) -> tuple[tuple[bool, dict[str, str]], ...]:
        return tuple(self._global_ops)

    def _add_rule(self, selector: Any, *, isolated: bool, cover: bool, env: Any) -> None:
        self._rules.append(
            ManagerRule(
                selector=_parse_selector(selector),
                isolated=isolated,
                cover=cover,
                env=_parse_env(env),
            )
        )

    def _add_global(self, *, cover: bool, env: Any) -> None:
        self._global_ops.append((cover, _parse_env(env)))

    def resolve(
        self,
        *,
        author: str,
        name: str,
        version: str,
        package_env: Mapping[str, str] | None,
        isolated: bool,
        configured: bool,
        system_env: Mapping[str, str] | None = None,
    ) -> dict[str, str] | None:
        """计算软件包的最终环境；返回 ``None`` 表示直接继承系统环境。"""
        system = os.environ if system_env is None else system_env
        matching = [
            rule
            for rule in self._rules
            if rule.selector.matches(name=name, author=author, version=version)
        ]

        # 没有任何包自身环境、包规则或全局规则时保持旧行为：继承系统环境。
        if not configured and not matching and not self._global_ops:
            return None

        env = dict(package_env or {}) if configured else {}
        env_isolated = isolated if configured else False
        for rule in matching:
            if rule.cover:
                env = dict(rule.env)
            else:
                env.update(rule.env)
            env_isolated = rule.isolated

        base: dict[str, str] | None = None
        for cover, extra in self._global_ops:
            if cover:
                base = dict(extra)
            elif base is None:
                base = {**system, **extra}
            else:
                base.update(extra)
        if base is None:
            base = dict(system)

        # area 模式忽略系统层（包括 global 设置的基础层）。
        if env_isolated:
            return env
        return {**base, **env}
