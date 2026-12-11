"""cherry 异常类型。"""

from __future__ import annotations


class CherryError(Exception):
    """所有 cherry 错误的基类。"""


class ManifestError(CherryError):
    """manifest.json 缺失、非法或字段不合法。"""


class PackageError(CherryError):
    """软件包文件缺失、格式错误或内容异常。"""


class InstallError(CherryError):
    """安装过程失败。"""


class StoreError(CherryError):
    """软件库查询、解析或卸载失败。"""


class EnvError(CherryError):
    """env.lua 执行失败。"""


class UninstallError(CherryError):
    """uninstall.lua 执行失败。"""


class DevkitError(CherryError):
    """调用内置 devkit 失败。"""
