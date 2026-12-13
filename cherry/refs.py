"""软件包名引用：``author@name[:version]`` 的解析。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .errors import StoreError


@dataclass
class Ref:
    """解析后的包名引用。

    支持的形式：

    * ``name``
    * ``name:version``
    * ``author@name``
    * ``author@name:version``
    * ``@author``（只用于搜索）
    """

    raw: str
    author: str | None = None
    name: str | None = None
    version: str | None = None
    author_only: bool = False

    def __str__(self) -> str:  # pragma: no cover - 调试用
        return self.raw


def parse_ref(text: str) -> Ref:
    """把用户输入的包名解析成 :class:`Ref`。"""
    raw = str(text).strip()
    if not raw:
        raise StoreError("软件包名不能为空")

    base = raw
    version: str | None = None
    if ":" in base:
        base, version = base.rsplit(":", 1)
        version = version.strip()
        if not version:
            raise StoreError(f"软件包名里的版本号为空: {raw}")

    author: str | None = None
    name: str | None = None
    author_only = False

    if "@" in base:
        if base.count("@") > 1:
            raise StoreError(f"软件包名格式错误（@ 过多）: {raw}")
        if base.startswith("@"):
            author = base[1:].strip()
            author_only = True
            if not author:
                raise StoreError(f"软件包名格式错误（作者名为空）: {raw}")
        else:
            author, name = (part.strip() for part in base.split("@", 1))
            if not author or not name:
                raise StoreError(f"软件包名格式错误: {raw}")
    else:
        name = base.strip()
        if not name:
            raise StoreError(f"软件包名格式错误: {raw}")

    if author_only and version is not None:
        raise StoreError(f"`@作者` 形式不能带版本号: {raw}")

    return Ref(raw=raw, author=author, name=name, version=version, author_only=author_only)


def parse_packname(text: Any) -> Ref:
    """解析 ``packname`` 的输入，必须写成 ``author@name[:version]``。"""
    ref = parse_ref(str(text))
    if ref.author_only or ref.author is None or ref.name is None:
        raise StoreError(
            f"packname 需要 作者名@软件名[:版本号] 的形式: {ref.raw!r}"
        )
    return ref
