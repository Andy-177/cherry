"""``cherry clean``：清理 cache 里的缓存软件包。"""

from __future__ import annotations

import shutil

from .config import CherryPaths


def clean_cache(paths: CherryPaths) -> tuple[int, list[str]]:
    """删除 cache 下的所有文件夹，返回 ``(删除数量, 失败信息)``。

    cache 顶层的文件夹就是安装/调试软件包时解压出来的缓存，例如
    ``<sha256>@<时间戳>/``。直接放在 cache 下的文件不属于缓存软件包，不会被删除。
    删除某个文件夹失败时继续尝试其它文件夹，并把失败信息返回给调用方。
    """
    cache = paths.cache
    if not cache.is_dir():
        return 0, []

    removed = 0
    failures: list[str] = []
    for entry in sorted(cache.iterdir()):
        if not entry.is_dir():
            continue
        try:
            shutil.rmtree(entry)
        except OSError as exc:
            failures.append(f"{entry}: {exc}")
        else:
            removed += 1
    return removed, failures
