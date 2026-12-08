"""``manifest.json`` 的读取与校验。

一个 cherry 软件包的 manifest 至少包含 ``name``、``author``、``version``；
其余字段均可选：

* ``desc``    一句话描述；
* ``readme``  readme 文件名；
* ``license`` 许可证文件名；
* ``recipe``  devkit 配方文件名（null 表示没有配方）；
* ``vcode``   数字版本号，越大越新，同一个 author@name 下不可重复。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import ManifestError
from .util import read_text


@dataclass
class Manifest:
    """解析后的 manifest。"""

    name: str
    author: str
    version: str
    desc: str = ""
    readme: str | None = None
    license: str | None = None
    recipe: str | None = None
    vcode: int = 0
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def full_name(self) -> str:
        """``author@name:version``。"""
        return f"{self.author}@{self.name}:{self.version}"

    @property
    def author_name(self) -> str:
        """``author@name``。"""
        return f"{self.author}@{self.name}"

    @property
    def has_vcode(self) -> bool:
        """manifest 里是否显式写了 ``vcode``。"""
        return "vcode" in self.raw

    def to_dict(self, *, packer: str | None = None, env: str | None = None) -> dict[str, Any]:
        """返回写回磁盘用的字典；可补上 ``packer`` / ``env`` 字段。"""
        data = dict(self.raw)
        data["name"] = self.name
        data["author"] = self.author
        data["version"] = self.version
        data["desc"] = self.desc
        data["readme"] = self.readme
        data["license"] = self.license
        data["recipe"] = self.recipe
        if "vcode" in self.raw:
            data["vcode"] = self.vcode
        if packer is not None:
            data["packer"] = packer
        if env is not None:
            data["env"] = env
        return data


_FORBIDDEN_COMPONENT_CHARS = ("/", "\\", ":", "@", "\0")


def _required_str(raw: dict[str, Any], key: str, where: str) -> str:
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f"{where}: 字段 {key!r} 必须是非空字符串")
    value = value.strip()
    if value in {".", ".."} or any(char in value for char in _FORBIDDEN_COMPONENT_CHARS):
        raise ManifestError(
            f"{where}: 字段 {key!r} 不能包含路径分隔符、':'、'@' 或 NUL: {value!r}"
        )
    return value


def _optional_str(raw: dict[str, Any], key: str, where: str) -> str | None:
    value = raw.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise ManifestError(f"{where}: 字段 {key!r} 必须是字符串或 null")
    value = value.strip()
    return value or None


def parse_manifest(raw: Any, where: str = "manifest.json") -> Manifest:
    """校验并转换一个 manifest 字典。"""
    if not isinstance(raw, dict):
        raise ManifestError(f"{where}: 顶层必须是 JSON 对象")

    name = _required_str(raw, "name", where)
    author = _required_str(raw, "author", where)
    version = _required_str(raw, "version", where)

    desc = raw.get("desc", "")
    if desc is None:
        desc = ""
    if not isinstance(desc, str):
        raise ManifestError(f"{where}: 字段 'desc' 必须是字符串")

    readme = _optional_str(raw, "readme", where)
    license_name = _optional_str(raw, "license", where)
    recipe = _optional_str(raw, "recipe", where)

    vcode = raw.get("vcode", 0)
    if vcode is None:
        vcode = 0
    if isinstance(vcode, bool) or not isinstance(vcode, int):
        raise ManifestError(f"{where}: 字段 'vcode' 必须是整数")

    return Manifest(
        name=name,
        author=author,
        version=version,
        desc=desc,
        readme=readme,
        license=license_name,
        recipe=recipe,
        vcode=vcode,
        raw=dict(raw),
    )


def load_manifest(path: Path) -> Manifest:
    """从 ``path`` 读取并校验 manifest。"""
    if not path.is_file():
        raise ManifestError(f"找不到 manifest: {path}")
    try:
        raw = json.loads(read_text(path))
    except json.JSONDecodeError as exc:
        raise ManifestError(f"{path} 不是合法 JSON: {exc}") from exc
    return parse_manifest(raw, str(path))
