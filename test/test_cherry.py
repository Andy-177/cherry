"""cherry 的核心行为测试（无需额外依赖，直接 ``python -m unittest``）。"""

from __future__ import annotations

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cherry import dkb, install_tools  # noqa: E402
from cherry.cache import clean_cache  # noqa: E402
from cherry.cli import _extract_env_flags, main as cli_main  # noqa: E402
from cherry.config import CherryPaths, load_paths  # noqa: E402
from cherry.devbox import devbox  # noqa: E402
from cherry.envmanager import EnvManager  # noqa: E402
from cherry.errors import (  # noqa: E402
    CherryError,
    InstallError,
    ManifestError,
    PackageError,
    StoreError,
    UninstallError,
)
from cherry.execute import exec_program, run as run_package, shell as shell_package  # noqa: E402
from cherry.installer import install_package  # noqa: E402
from cherry.lua import run_script, table_to_dict  # noqa: E402
from cherry.manifest import parse_manifest  # noqa: E402
from cherry.package import PackageArchive  # noqa: E402
from cherry.store import (  # noqa: E402
    installed_packages,
    parse_ref,
    resolve_many,
    resolve_one,
    search_packages,
    uninstall,
)
from cherry.util import root_file  # noqa: E402

SYSTEM = dkb.system()

INSTALL_LUA = f"""local system = pyeval("get_system_info()")
if system ~= "{SYSTEM}" then
    print("Only supports {SYSTEM}")
else
    packer("{SYSTEM}")
    install()
end
"""

ENV_LUA = """local env = {
    CHERRY_TEST = "yes",
    CHERRY_MAIN = software()
}
envconfig(env)
main("main.bat")
"""


def make_files(
    manifest: dict,
    *,
    env: bool = True,
    install: bool = True,
    install_lua: str | None = None,
    env_lua: str | None = None,
) -> dict[str, bytes]:
    files: dict[str, bytes] = {
        "manifest.json": json.dumps(manifest, ensure_ascii=False).encode("utf-8"),
        "readme.txt": b"readme text",
        "License.txt": b"MIT",
        "script/readme.txt": b"nested readme",
        f"softwares/{SYSTEM}/main.bat": b"@echo off\r\necho main\r\n",
        f"softwares/{SYSTEM}/tool.bat": b"@echo off\r\necho tool\r\n",
    }
    if env:
        files["env.lua"] = (env_lua if env_lua is not None else ENV_LUA).encode("utf-8")
    if install:
        files["install.lua"] = (install_lua if install_lua is not None else INSTALL_LUA).encode(
            "utf-8"
        )
    return files


def write_zip(path: Path, files: dict[str, bytes], *, prefix: str = "") -> Path:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(prefix + name, data)
    return path


def make_package(directory: Path, manifest: dict, *, chy: bool = False, prefix: str = "") -> Path:
    suffix = ".chy" if chy else ".zip"
    path = directory / (manifest["name"] + suffix)
    write_zip(path, make_files(manifest), prefix=prefix)
    if chy:
        path.write_bytes(b"chy" + path.read_bytes())
    return path


def manifest(**overrides) -> dict:
    data = {
        "name": "example",
        "author": "examplea",
        "version": "1.0.0",
        "vcode": 0,
        "desc": "This is an example",
        "readme": "readme.txt",
        "license": "License.txt",
    }
    data.update(overrides)
    return data


class BaseCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = Path(tempfile.mkdtemp(prefix="cherry-test-"))
        self.paths = CherryPaths(config_file=self.temp / "chconfig.lua", root=self.temp / "home")

    def tearDown(self) -> None:
        shutil.rmtree(self.temp, ignore_errors=True)

    def install(self, package: Path) -> Path:
        with redirect_stdout(io.StringIO()):
            result = install_package(package, self.paths, yes=True, no=False)
        self.assertIsNotNone(result)
        return result


class ManifestTests(unittest.TestCase):
    def test_required_fields(self) -> None:
        with self.assertRaises(ManifestError):
            parse_manifest({"name": "x", "version": "1", "vcode": 0})
        with self.assertRaises(ManifestError):
            parse_manifest({"name": "x", "author": "a", "version": 1, "vcode": 0})
        with self.assertRaises(ManifestError):
            parse_manifest({"name": "x", "author": "a", "version": "1"})

    def test_required_vcode(self) -> None:
        for value in (None, True, False, "1", 1.5, [1]):
            with self.assertRaises(ManifestError):
                parse_manifest({"name": "x", "author": "a", "version": "1", "vcode": value})

    def test_optional_defaults(self) -> None:
        parsed = parse_manifest({"name": "x", "author": "a", "version": "1", "vcode": 0})
        self.assertEqual(parsed.desc, "")
        self.assertIsNone(parsed.readme)

    def test_vcode_kept_in_dict(self) -> None:
        parsed = parse_manifest({"name": "x", "author": "a", "version": "1", "vcode": 3})
        self.assertEqual(parsed.vcode, 3)
        self.assertEqual(parsed.to_dict()["vcode"], 3)


class UtilTests(BaseCase):
    def test_root_file_is_literal_filename(self) -> None:
        (self.temp / "readme.txt").write_text("root", encoding="utf-8")
        script = self.temp / "script"
        script.mkdir()
        (script / "readme.txt").write_text("nested", encoding="utf-8")

        self.assertEqual(root_file(self.temp, "readme.txt"), self.temp / "readme.txt")
        self.assertIsNone(root_file(self.temp, "script/readme.txt"))
        self.assertIsNone(root_file(self.temp, "script\\readme.txt"))
        self.assertIsNone(root_file(self.temp, "../readme.txt"))
        self.assertIsNone(root_file(self.temp, "missing.txt"))


class RefTests(unittest.TestCase):
    def test_forms(self) -> None:
        self.assertEqual(parse_ref("name").name, "name")
        self.assertEqual(parse_ref("name:1.0").version, "1.0")
        self.assertEqual(parse_ref("author@name").author, "author")
        self.assertEqual(parse_ref("author@name:1.0").name, "name")
        self.assertTrue(parse_ref("@author").author_only)

    def test_bad_forms(self) -> None:
        for text in ("", "@", "a@", "@a:1", "a@@b"):
            with self.assertRaises(StoreError):
                parse_ref(text)


class ArchiveTests(BaseCase):
    def test_flat_zip(self) -> None:
        path = make_package(self.temp, manifest())
        archive = PackageArchive(path)
        self.assertEqual(archive.format, "zip")
        self.assertEqual(archive.manifest.name, "example")
        self.assertEqual(archive.readme_text(), "readme text")
        self.assertEqual(archive.license_text(), "MIT")

    def test_chy(self) -> None:
        path = make_package(self.temp, manifest(), chy=True)
        archive = PackageArchive(path)
        self.assertEqual(archive.format, "chy")
        self.assertEqual(archive.manifest.author, "examplea")

    def test_single_top_level_directory(self) -> None:
        path = make_package(self.temp, manifest(), prefix="example/")
        archive = PackageArchive(path)
        self.assertEqual(archive.prefix, "example/")
        self.assertEqual(archive.read_text("readme.txt"), "readme text")

    def test_readme_field_is_not_a_path(self) -> None:
        path = make_package(self.temp, manifest(readme="script/readme.txt"))
        archive = PackageArchive(path)
        with self.assertRaises(PackageError):
            archive.readme_text()

    def test_read_text_ignores_nested_files(self) -> None:
        path = make_package(self.temp, manifest())
        archive = PackageArchive(path)
        with self.assertRaises(PackageError):
            archive.read_text("script/readme.txt")

    def test_bad_chy_magic(self) -> None:
        path = self.temp / "bad.chy"
        path.write_bytes(b"not a zip")
        with self.assertRaises(PackageError):
            PackageArchive(path)


class InstallTests(BaseCase):
    def test_install_layout_and_manifest(self) -> None:
        package = make_package(self.temp, manifest())
        target = self.install(package)

        self.assertEqual(target, self.paths.store / "examplea" / "example" / "1.0.0")
        self.assertTrue((target / "software" / "main.bat").is_file())
        self.assertTrue((target / "install.lua").is_file())
        self.assertTrue((target / "env.lua").is_file())
        self.assertTrue((target / "readme.txt").is_file())
        self.assertTrue((target / "License.txt").is_file())
        self.assertFalse((target / "softwares").exists())
        self.assertFalse((target / "script").exists())

        stored = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(stored, manifest())
        self.assertNotIn("packer", stored)
        self.assertNotIn("env", stored)

        packages = installed_packages(self.paths)
        self.assertEqual(len(packages), 1)
        self.assertEqual(packages[0].full_name, "examplea@example:1.0.0")

    def test_duplicate_version_rejected(self) -> None:
        package = make_package(self.temp, manifest())
        self.install(package)
        with self.assertRaises(InstallError):
            self.install(package)

    def test_duplicate_vcode_rejected(self) -> None:
        first = make_package(self.temp, manifest(vcode=7))
        self.install(first)
        second_manifest = manifest(version="2.0.0", vcode=7)
        second = self.temp / "second.zip"
        write_zip(second, make_files(second_manifest))
        with self.assertRaises(InstallError):
            self.install(second)

    def test_missing_vcode_rejected(self) -> None:
        data = manifest()
        data.pop("vcode")
        package = self.temp / "novcode.zip"
        write_zip(package, make_files(data))
        with self.assertRaises(ManifestError):
            self.install(package)
        self.assertEqual(installed_packages(self.paths), [])

    def test_duplicate_version_with_different_vcode_rejected(self) -> None:
        self.install(make_package(self.temp, manifest(version="1.0.0", vcode=1)))
        second = self.temp / "second.zip"
        write_zip(second, make_files(manifest(version="1.0.0", vcode=2)))
        with self.assertRaises(InstallError):
            self.install(second)

    def test_same_vcode_different_package_allowed(self) -> None:
        self.install(make_package(self.temp, manifest(name="one", vcode=7)))
        second = self.temp / "second.zip"
        write_zip(second, make_files(manifest(name="two", vcode=7)))
        self.install(second)
        self.assertEqual(len(installed_packages(self.paths)), 2)

    def test_latest_resolution(self) -> None:
        old = make_package(self.temp, manifest(version="1.0.0", vcode=1))
        new = self.temp / "new.zip"
        write_zip(new, make_files(manifest(version="2.0.0", vcode=2)))
        self.install(old)
        self.install(new)

        latest = resolve_one(self.paths, parse_ref("example"))
        self.assertEqual(latest.version, "2.0.0")
        self.assertEqual(len(resolve_many(self.paths, parse_ref("examplea@example"))), 2)
        self.assertEqual(search_packages(self.paths, "@examplea")[0].author, "examplea")

    def test_latest_uses_vcode_only(self) -> None:
        older_version = make_package(self.temp, manifest(version="1.0.0", vcode=10))
        newer_version = self.temp / "newer-version.zip"
        write_zip(newer_version, make_files(manifest(version="9.9.9", vcode=1)))
        self.install(older_version)
        self.install(newer_version)

        latest = resolve_one(self.paths, parse_ref("example"))
        self.assertEqual(latest.version, "1.0.0")
        self.assertEqual(latest.vcode, 10)

    def test_install_lua_dkrun_runs_recipe(self) -> None:
        install_lua = f'dkrun("recipe.json")\npacker("{SYSTEM}")\ninstall()\n'
        files = make_files(manifest(), install_lua=install_lua)
        files["recipe.json"] = b"{}"
        package = self.temp / "dkrun.zip"
        write_zip(package, files)

        with mock.patch("cherry.installer.dkb.devkit", return_value=0) as devkit:
            target = self.install(package)

        devkit.assert_called_once_with(["build", "recipe.json"])
        self.assertTrue((target / "software" / "main.bat").is_file())

    def test_dkrun_is_not_a_path(self) -> None:
        install_lua = f'dkrun("script/recipe.json")\npacker("{SYSTEM}")\ninstall()\n'
        files = make_files(manifest(), install_lua=install_lua)
        files["script/recipe.json"] = b"{}"
        package = self.temp / "bad-recipe.zip"
        write_zip(package, files)

        with mock.patch("cherry.installer.dkb.devkit", return_value=0) as devkit:
            with self.assertRaises(InstallError):
                self.install(package)
        devkit.assert_not_called()
        self.assertEqual(installed_packages(self.paths), [])

    def test_dkrun_failure_aborts_install(self) -> None:
        install_lua = f'dkrun("recipe.json")\npacker("{SYSTEM}")\ninstall()\n'
        files = make_files(manifest(), install_lua=install_lua)
        files["recipe.json"] = b"{}"
        package = self.temp / "failed-recipe.zip"
        write_zip(package, files)

        with mock.patch("cherry.installer.dkb.devkit", return_value=1):
            with self.assertRaises(InstallError):
                self.install(package)
        self.assertEqual(installed_packages(self.paths), [])

    def test_install_lua_asset_helpers(self) -> None:
        install_lua = (
            'dl("https://example.com/tool.zip")\n'
            'unzip("tool.zip")\n'
            'push("tool")\n'
            'runshell({"echo", "hello"})\n'
            f'packer("{SYSTEM}")\n'
            "install()\n"
        )
        files = make_files(manifest(), install_lua=install_lua)
        package = self.temp / "asset-helpers.zip"
        write_zip(package, files)

        with (
            mock.patch(
                "cherry.installer.install_tools.download", return_value=Path("tool.zip")
            ) as download,
            mock.patch(
                "cherry.installer.install_tools.unzip", return_value=Path("tool")
            ) as unzip,
            mock.patch(
                "cherry.installer.install_tools.push", return_value=Path("softwares/tool")
            ) as push,
            mock.patch("cherry.installer.install_tools.run_shell", return_value=0) as shell,
        ):
            target = self.install(package)

        self.assertEqual(download.call_args.args[0], "https://example.com/tool.zip")
        self.assertEqual(unzip.call_args.args[0], "tool.zip")
        self.assertEqual(push.call_args.args[0], "tool")
        self.assertEqual(shell.call_args.args[0], ["echo", "hello"])
        self.assertTrue((target / "software" / "main.bat").is_file())

    def test_install_lua_copy_helper(self) -> None:
        install_lua = (
            'copy("bin/example.exe", "win_amd64/bin")\n'
            f'packer("{SYSTEM}")\n'
            "install()\n"
        )
        files = make_files(manifest(), install_lua=install_lua)
        files["cache/bin/example.exe"] = b"exe"
        package = self.temp / "copy-helper.zip"
        write_zip(package, files)

        target = self.install(package)

        self.assertEqual((target / "software" / "bin" / "example.exe").read_bytes(), b"exe")

    def test_install_lua_can_use_package_software_directly(self) -> None:
        files = make_files(manifest(), install_lua="install()\n")
        for key in (f"softwares/{SYSTEM}/main.bat", f"softwares/{SYSTEM}/tool.bat"):
            files.pop(key)
        files["software/direct.bat"] = b"@echo off\r\necho direct\r\n"
        package = self.temp / "direct-software.zip"
        write_zip(package, files)

        target = self.install(package)

        self.assertTrue((target / "software" / "direct.bat").is_file())
        self.assertFalse((target / "softwares").exists())

    def test_packer_replaces_existing_software(self) -> None:
        install_lua = f'packer("{SYSTEM}")\ninstall()\n'
        files = make_files(manifest(), install_lua=install_lua)
        files["software/stale.txt"] = b"stale"
        package = self.temp / "packer-replaces.zip"
        write_zip(package, files)

        target = self.install(package)

        self.assertTrue((target / "software" / "main.bat").is_file())
        self.assertFalse((target / "software" / "stale.txt").exists())

    def test_packer_accepts_arbitrary_candidate_name(self) -> None:
        install_lua = 'packer("portable_edition")\ninstall()\n'
        files = make_files(manifest(), install_lua=install_lua)
        for key in (f"softwares/{SYSTEM}/main.bat", f"softwares/{SYSTEM}/tool.bat"):
            files.pop(key)
        files["softwares/portable_edition/main.bat"] = b"@echo off\r\necho portable\r\n"
        package = self.temp / "candidate-name.zip"
        write_zip(package, files)

        target = self.install(package)

        self.assertEqual(
            (target / "software" / "main.bat").read_bytes(),
            b"@echo off\r\necho portable\r\n",
        )

    def test_install_requires_software_directory(self) -> None:
        files = make_files(manifest(), install_lua="install()\n")
        for key in (f"softwares/{SYSTEM}/main.bat", f"softwares/{SYSTEM}/tool.bat"):
            files.pop(key)
        package = self.temp / "no-software.zip"
        write_zip(package, files)

        with self.assertRaises(InstallError):
            self.install(package)
        self.assertEqual(installed_packages(self.paths), [])

    def _uninstall(self, ref: str = "example") -> str:
        output = io.StringIO()
        with redirect_stdout(output):
            uninstall(self.paths, resolve_many(self.paths, parse_ref(ref)))
        return output.getvalue()

    def test_uninstall(self) -> None:
        self.install(make_package(self.temp, manifest()))
        self._uninstall()
        self.assertEqual(installed_packages(self.paths), [])
        self.assertFalse((self.paths.store / "examplea").exists())

    def _package_with_uninstall(
        self, filename: str, script: str, **overrides
    ) -> Path:
        files = make_files(manifest(**overrides))
        files["uninstall.lua"] = script.encode("utf-8")
        package = self.temp / filename
        write_zip(package, files)
        return package

    def test_uninstall_script_runs_before_delete(self) -> None:
        script = (
            'runshell(pyeval("__import__(\'pathlib\').Path.home()"), {"echo", "hello"})\n'
        )
        package = self._package_with_uninstall("uninstall-home.zip", script)
        target = self.install(package)
        expected_cwd = str(Path.home().resolve())

        def fake_run(line: str, cwd: str, shell: bool):
            self.assertTrue(target.is_dir())
            return mock.Mock(returncode=0)

        with mock.patch("cherry.install_tools.subprocess.run", side_effect=fake_run) as run:
            output = self._uninstall()

        run.assert_called_once_with("echo hello", cwd=expected_cwd, shell=True)
        self.assertIn(f"工作目录: {expected_cwd}", output)
        self.assertIn("执行命令: echo hello", output)
        self.assertFalse(target.exists())

    def test_uninstall_script_relative_cwd_uses_package_root(self) -> None:
        package = self._package_with_uninstall(
            "uninstall-relative.zip", 'runshell("sub", {"echo", "hi"})\n'
        )
        target = self.install(package)
        (target / "sub").mkdir()
        expected_cwd = str((target / "sub").resolve())

        with mock.patch(
            "cherry.install_tools.subprocess.run", return_value=mock.Mock(returncode=0)
        ) as run:
            self._uninstall()

        run.assert_called_once_with("echo hi", cwd=expected_cwd, shell=True)
        self.assertFalse(target.exists())

    def test_uninstall_script_failure_keeps_package(self) -> None:
        script = 'runshell("sub", {"false"})\n'
        package = self._package_with_uninstall("uninstall-fail.zip", script)
        target = self.install(package)
        (target / "sub").mkdir()

        with mock.patch(
            "cherry.install_tools.subprocess.run", return_value=mock.Mock(returncode=1)
        ):
            with self.assertRaises(UninstallError):
                self._uninstall()

        self.assertTrue(target.is_dir())
        self.assertEqual(len(installed_packages(self.paths)), 1)

    def test_uninstall_script_missing_cwd_keeps_package(self) -> None:
        package = self._package_with_uninstall(
            "uninstall-missing-cwd.zip", 'runshell("missing", {"echo", "hi"})\n'
        )
        target = self.install(package)

        with self.assertRaises(UninstallError):
            self._uninstall()

        self.assertTrue(target.is_dir())

    def test_uninstall_script_runs_for_every_version(self) -> None:
        first = self._package_with_uninstall(
            "uninstall-v1.zip",
            'runshell("sub", {"echo", "one"})\n',
            version="1.0.0",
            vcode=1,
        )
        second = self._package_with_uninstall(
            "uninstall-v2.zip",
            'runshell("sub", {"echo", "two"})\n',
            version="2.0.0",
            vcode=2,
        )
        first_target = self.install(first)
        second_target = self.install(second)
        (first_target / "sub").mkdir()
        (second_target / "sub").mkdir()

        with mock.patch(
            "cherry.install_tools.subprocess.run", return_value=mock.Mock(returncode=0)
        ) as run:
            self._uninstall()

        self.assertEqual(run.call_count, 2)
        self.assertEqual(installed_packages(self.paths), [])


class DevboxTests(BaseCase):
    def _archive(self, name: str, files: dict[str, bytes] | None = None) -> Path:
        package = self.temp / name
        content = make_files(manifest(), env=False, install=False)
        content.update(files or {})
        write_zip(package, content)
        return package

    def test_default_recipe_is_recipe_json(self) -> None:
        package = self._archive("devbox.zip", {"recipe.json": b"{}"})
        with mock.patch("cherry.devbox.dkb.devkit", return_value=0) as devkit:
            code = devbox(["build", str(package)], self.paths)

        self.assertEqual(code, 0)
        devkit.assert_called_once_with(["build", "recipe.json"])

    def test_recipe_option_selects_root_file(self) -> None:
        package = self._archive("devbox-custom.zip", {"custom.json": b"{}"})
        with mock.patch("cherry.devbox.dkb.devkit", return_value=0) as devkit:
            devbox(["build", str(package), "--recipe", "custom.json"], self.paths)

        devkit.assert_called_once_with(["build", "custom.json"])

    def test_missing_recipe_returns_nonzero(self) -> None:
        package = self._archive("devbox-missing.zip")
        with mock.patch("cherry.devbox.dkb.devkit", return_value=0) as devkit:
            with redirect_stdout(io.StringIO()) as output:
                code = devbox(["build", str(package)], self.paths)

        self.assertEqual(code, 1)
        self.assertIn("该软件包没有配方", output.getvalue())
        devkit.assert_not_called()


class InstallToolsTests(BaseCase):
    def _cache(self) -> Path:
        cache = self.temp / "cache"
        cache.mkdir(parents=True, exist_ok=True)
        return cache

    def test_unzip_flat_uses_archive_stem(self) -> None:
        cache = self._cache()
        write_zip(cache / "tool.zip", {"a.txt": b"a", "sub/b.txt": b"b"})

        with redirect_stdout(io.StringIO()) as output:
            target = install_tools.unzip("tool.zip", cache)

        self.assertEqual(target, cache / "tool")
        self.assertEqual((target / "a.txt").read_bytes(), b"a")
        self.assertEqual((target / "sub" / "b.txt").read_bytes(), b"b")
        self.assertIn("正在解压tool.zip", output.getvalue())

    def test_unzip_single_root_folder_is_hoisted(self) -> None:
        cache = self._cache()
        write_zip(cache / "tool.zip", {"bin/tool.exe": b"x"}, prefix="tool-main/")

        with redirect_stdout(io.StringIO()):
            target = install_tools.unzip("tool.zip", cache)

        self.assertEqual(target, cache / "tool-main")
        self.assertEqual((target / "bin" / "tool.exe").read_bytes(), b"x")
        self.assertFalse((cache / "tool" / "tool-main").exists())

    def test_unzip_rejects_path_escape(self) -> None:
        cache = self._cache()
        write_zip(cache / "bad.zip", {"../evil.txt": b"x"})

        with redirect_stdout(io.StringIO()):
            with self.assertRaises(InstallError):
                install_tools.unzip("bad.zip", cache)
        self.assertFalse((cache.parent / "evil.txt").exists())

    def test_unzip_rejects_outside_cache(self) -> None:
        cache = self._cache()
        write_zip(cache / "tool.zip", {"a.txt": b"a"})

        with self.assertRaises(InstallError):
            install_tools.unzip("../tool.zip", cache)

    def test_download_into_cache(self) -> None:
        cache = self._cache()

        def fake_download(url: str, **kwargs):
            target = Path(kwargs["save_path"]) / kwargs["filename"]
            target.write_bytes(b"data")
            return target

        with (
            mock.patch("littledl.download_file_sync", side_effect=fake_download) as download,
            redirect_stdout(io.StringIO()) as output,
        ):
            target = install_tools.download("https://example.com/tool.zip", cache)

        self.assertEqual(target, cache / "tool.zip")
        self.assertEqual(target.read_bytes(), b"data")
        self.assertIn("正在下载tool.zip", output.getvalue())
        self.assertFalse(download.call_args.kwargs["resume"])
        self.assertIsNotNone(download.call_args.kwargs["progress_callback"])

    def test_download_creates_cache_dir(self) -> None:
        cache = self.temp / "missing" / "cache"

        def fake_download(url: str, **kwargs):
            target = Path(kwargs["save_path"]) / kwargs["filename"]
            target.write_bytes(b"data")
            return target

        with (
            mock.patch("littledl.download_file_sync", side_effect=fake_download),
            redirect_stdout(io.StringIO()),
        ):
            target = install_tools.download("https://example.com/tool.zip", cache)

        self.assertTrue(cache.is_dir())
        self.assertEqual(target.read_bytes(), b"data")

    def test_download_skips_existing_file(self) -> None:
        cache = self._cache()
        (cache / "tool.zip").write_bytes(b"old")

        with (
            mock.patch("littledl.download_file_sync") as download,
            redirect_stdout(io.StringIO()) as output,
        ):
            target = install_tools.download("https://example.com/tool.zip", cache)

        self.assertEqual(target.read_bytes(), b"old")
        self.assertIn("跳过下载", output.getvalue())
        download.assert_not_called()

    def test_push_copies_folder_into_softwares(self) -> None:
        cache = self._cache()
        source = cache / "tool"
        (source / "bin").mkdir(parents=True)
        (source / "bin" / "tool.exe").write_bytes(b"bin")

        target = install_tools.push("tool", cache, self.temp / "softwares")

        self.assertEqual(target, self.temp / "softwares" / "tool")
        self.assertEqual((target / "bin" / "tool.exe").read_bytes(), b"bin")
        self.assertTrue((source / "bin" / "tool.exe").is_file())

    def test_push_accepts_absolute_path_inside_cache(self) -> None:
        cache = self._cache()
        source = cache / "tool"
        source.mkdir()
        (source / "tool.exe").write_bytes(b"bin")

        target = install_tools.push(str(source), cache, self.temp / "softwares")

        self.assertEqual(target, self.temp / "softwares" / "tool")
        self.assertEqual((target / "tool.exe").read_bytes(), b"bin")

    def test_copy_file_into_softwares_dir(self) -> None:
        cache = self._cache()
        (cache / "bin").mkdir()
        (cache / "bin" / "example.exe").write_bytes(b"exe")

        target = install_tools.copy(
            "bin\\example.exe", "win_amd64\\bin", cache, self.temp / "softwares"
        )

        expected = self.temp / "softwares" / "win_amd64" / "bin" / "example.exe"
        self.assertEqual(target, expected.resolve())
        self.assertEqual(target.read_bytes(), b"exe")
        self.assertTrue((cache / "bin" / "example.exe").is_file())

    def test_copy_folder_into_softwares_dir(self) -> None:
        cache = self._cache()
        source = cache / "tool"
        (source / "bin").mkdir(parents=True)
        (source / "bin" / "tool.exe").write_bytes(b"bin")

        target = install_tools.copy("tool", "win_amd64/bin", cache, self.temp / "softwares")

        expected = self.temp / "softwares" / "win_amd64" / "bin" / "tool"
        self.assertEqual(target, expected.resolve())
        self.assertEqual((target / "bin" / "tool.exe").read_bytes(), b"bin")

    def test_copy_rejects_outside_paths(self) -> None:
        cache = self._cache()
        (cache / "tool.exe").write_bytes(b"bin")

        with self.assertRaises(InstallError):
            install_tools.copy("tool.exe", "../outside", cache, self.temp / "softwares")
        with self.assertRaises(InstallError):
            install_tools.copy(
                str(self.temp / "outside.exe"), "win_amd64", cache, self.temp / "softwares"
            )

    def test_runshell_uses_cache_as_cwd(self) -> None:
        cache = self._cache()
        completed = mock.Mock(returncode=0)
        output = io.StringIO()

        with (
            mock.patch("cherry.install_tools.subprocess.run", return_value=completed) as run,
            redirect_stdout(output),
        ):
            code = install_tools.run_shell(["echo", "hello"], cache)

        self.assertEqual(code, 0)
        run.assert_called_once_with("echo hello", cwd=str(cache), shell=True)
        self.assertIn(f"工作目录: {cache}", output.getvalue())
        self.assertIn("执行命令: echo hello", output.getvalue())

    def test_runshell_failure_raises(self) -> None:
        cache = self._cache()
        completed = mock.Mock(returncode=1)

        with (
            mock.patch("cherry.install_tools.subprocess.run", return_value=completed),
            redirect_stdout(io.StringIO()),
        ):
            with self.assertRaises(InstallError):
                install_tools.run_shell(["false"], cache)

    def test_runshell_rejects_nested_commands(self) -> None:
        with self.assertRaises(InstallError):
            install_tools.run_shell([["echo", "hello"], ["echo", "world"]], self._cache())


class CacheTests(BaseCase):
    def test_clean_removes_cached_folders_but_keeps_files(self) -> None:
        cache = self.paths.cache
        first = cache / "hash@1"
        second = cache / "hash@2"
        (first / "cache").mkdir(parents=True)
        (first / "cache" / "tool.zip").write_bytes(b"zip")
        second.mkdir(parents=True)
        keep = cache / "note.txt"
        keep.write_text("keep", encoding="utf-8")

        removed, failures = clean_cache(self.paths)

        self.assertEqual(removed, 2)
        self.assertEqual(failures, [])
        self.assertFalse(first.exists())
        self.assertFalse(second.exists())
        self.assertTrue(keep.is_file())

    def test_clean_without_cache(self) -> None:
        removed, failures = clean_cache(self.paths)

        self.assertEqual(removed, 0)
        self.assertEqual(failures, [])
        self.assertFalse(self.paths.cache.exists())

    def test_clean_continues_after_failure(self) -> None:
        cache = self.paths.cache
        first = cache / "hash@1"
        second = cache / "hash@2"
        first.mkdir(parents=True)
        second.mkdir()

        def fake_rmtree(path):
            if Path(path) == first:
                raise OSError("locked")
            Path(path).rmdir()

        with mock.patch("cherry.cache.shutil.rmtree", side_effect=fake_rmtree):
            removed, failures = clean_cache(self.paths)

        self.assertEqual(removed, 1)
        self.assertEqual(len(failures), 1)
        self.assertIn(str(first), failures[0])
        self.assertTrue(first.is_dir())
        self.assertFalse(second.exists())


class ExecuteTests(BaseCase):
    def setUp(self) -> None:
        super().setUp()
        self.target = self.install(make_package(self.temp, manifest()))

    def _completed(self, returncode: int = 0):
        result = mock.Mock()
        result.returncode = returncode
        return result

    def test_run_uses_package_env(self) -> None:
        with mock.patch("cherry.execute.subprocess.run", return_value=self._completed()) as run:
            code = run_package(resolve_one(self.paths, parse_ref("example")), ["a", "b"])
        self.assertEqual(code, 0)
        args, kwargs = run.call_args
        self.assertEqual(Path(args[0][0]).name, "main.bat")
        self.assertEqual(list(args[0][1:]), ["a", "b"])
        self.assertEqual(Path(kwargs["cwd"]), self.target / "software")
        self.assertEqual(kwargs["env"]["CHERRY_TEST"], "yes")
        self.assertEqual(kwargs["env"]["CHERRY_MAIN"], str(self.target / "software"))

    def test_envconfig_overlays_system_env(self) -> None:
        with (
            mock.patch.dict(os.environ, {"CHERRY_SYSTEM_ONLY": "1"}),
            mock.patch("cherry.execute.subprocess.run", return_value=self._completed()) as run,
        ):
            run_package(resolve_one(self.paths, parse_ref("example")), [])

        env = run.call_args.kwargs["env"]
        self.assertEqual(env["CHERRY_SYSTEM_ONLY"], "1")
        self.assertEqual(env["CHERRY_TEST"], "yes")

    def _install_area_package(self) -> Path:
        env_lua = """local env = {
    CHERRY_TEST = "isolated",
    CHERRY_MAIN = software()
}
areaconfig(env)
main("main.bat")
"""
        files = make_files(manifest(name="area"), env_lua=env_lua)
        package = self.temp / "area-env.zip"
        write_zip(package, files)
        return self.install(package)

    def test_areaconfig_replaces_system_env(self) -> None:
        target = self._install_area_package()
        package = resolve_one(self.paths, parse_ref("area"))
        with (
            mock.patch.dict(os.environ, {"CHERRY_SYSTEM_ONLY": "1"}),
            mock.patch("cherry.execute.subprocess.run", return_value=self._completed()) as run,
        ):
            run_package(package, [])

        self.assertEqual(
            run.call_args.kwargs["env"],
            {
                "CHERRY_TEST": "isolated",
                "CHERRY_MAIN": str(target / "software"),
            },
        )

    def test_force_area_treats_envconfig_as_area(self) -> None:
        package = resolve_one(self.paths, parse_ref("example"))
        with (
            mock.patch.dict(os.environ, {"CHERRY_SYSTEM_ONLY": "1"}),
            mock.patch("cherry.execute.subprocess.run", return_value=self._completed()) as run,
        ):
            run_package(package, [], force_isolated=True)

        self.assertEqual(
            run.call_args.kwargs["env"],
            {
                "CHERRY_TEST": "yes",
                "CHERRY_MAIN": str(self.target / "software"),
            },
        )

    def test_force_env_treats_areaconfig_as_env(self) -> None:
        self._install_area_package()
        package = resolve_one(self.paths, parse_ref("area"))
        with (
            mock.patch.dict(os.environ, {"CHERRY_SYSTEM_ONLY": "1"}),
            mock.patch("cherry.execute.subprocess.run", return_value=self._completed()) as run,
        ):
            run_package(package, [], force_isolated=False)

        env = run.call_args.kwargs["env"]
        self.assertEqual(env["CHERRY_SYSTEM_ONLY"], "1")
        self.assertEqual(env["CHERRY_TEST"], "isolated")

    def test_no_env_ignores_areaconfig(self) -> None:
        self._install_area_package()
        package = resolve_one(self.paths, parse_ref("area"))
        with mock.patch("cherry.execute.subprocess.run", return_value=self._completed()) as run:
            run_package(package, [], no_env=True)
        self.assertIsNone(run.call_args.kwargs["env"])

    def test_no_env_keeps_system_env(self) -> None:
        with mock.patch("cherry.execute.subprocess.run", return_value=self._completed()) as run:
            run_package(resolve_one(self.paths, parse_ref("example")), [], no_env=True)
        kwargs = run.call_args.kwargs
        self.assertIsNone(kwargs["env"])

    def test_exec_and_shell(self) -> None:
        package = resolve_one(self.paths, parse_ref("example"))
        with mock.patch("cherry.execute.subprocess.run", return_value=self._completed()) as run:
            exec_program(package, "tool.bat", ["x"])
        self.assertEqual(Path(run.call_args.args[0][0]).name, "tool.bat")

        with mock.patch("cherry.execute.subprocess.run", return_value=self._completed()) as run:
            shell_package(package, ["echo", "hi"])
        self.assertEqual(run.call_args.kwargs["cwd"], str(self.target / "software"))
        self.assertIs(run.call_args.kwargs["shell"], True)

    def test_envmanager_applies_to_run(self) -> None:
        manager = EnvManager()
        manager.env.override(
            {"name": "example", "author": "examplea"},
            {"CHERRY_MANAGED": "yes"},
        )
        with (
            mock.patch.dict(os.environ, {"CHERRY_SYSTEM_ONLY": "1"}),
            mock.patch("cherry.execute.subprocess.run", return_value=self._completed()) as run,
        ):
            run_package(resolve_one(self.paths, parse_ref("example")), [], envmanager=manager)

        env = run.call_args.kwargs["env"]
        self.assertEqual(env["CHERRY_SYSTEM_ONLY"], "1")
        self.assertEqual(env["CHERRY_TEST"], "yes")
        self.assertEqual(env["CHERRY_MANAGED"], "yes")

    def test_envmanager_applies_without_env_lua(self) -> None:
        manager = EnvManager()
        manager.env.override(
            {"name": "example", "author": "examplea"},
            {"CHERRY_MANAGED": "yes"},
        )
        with (
            mock.patch.dict(os.environ, {"CHERRY_SYSTEM_ONLY": "1"}),
            mock.patch("cherry.execute.subprocess.run", return_value=self._completed()) as run,
        ):
            run_package(
                resolve_one(self.paths, parse_ref("example")),
                [],
                no_env=True,
                envmanager=manager,
            )

        env = run.call_args.kwargs["env"]
        self.assertEqual(env["CHERRY_SYSTEM_ONLY"], "1")
        self.assertEqual(env["CHERRY_MANAGED"], "yes")
        self.assertNotIn("CHERRY_TEST", env)


class EnvManagerTests(unittest.TestCase):
    def _resolve(
        self,
        manager: EnvManager,
        *,
        package_env: dict[str, str] | None = None,
        isolated: bool = False,
        configured: bool = True,
        version: str = "1.0.0",
        author: str = "examplea",
        name: str = "example",
        system: dict[str, str] | None = None,
    ) -> dict[str, str] | None:
        return manager.resolve(
            author=author,
            name=name,
            version=version,
            package_env=package_env or {},
            isolated=isolated,
            configured=configured,
            system_env={} if system is None else system,
        )

    def test_env_override_overlays_package_env(self) -> None:
        manager = EnvManager()
        manager.env.override(
            {"name": "example", "author": "examplea"},
            {"EXTRA": "1", "BOOL": True},
        )

        env = self._resolve(
            manager,
            package_env={"PKG": "p"},
            system={"SYS": "s"},
        )

        self.assertEqual(env, {"SYS": "s", "PKG": "p", "EXTRA": "1", "BOOL": "1"})

    def test_env_cover_replaces_package_env_keeps_system(self) -> None:
        manager = EnvManager()
        manager.env.cover(
            {"name": "example", "author": "examplea"},
            {"ONLY": "yes"},
        )

        env = self._resolve(
            manager,
            package_env={"PKG": "p"},
            system={"SYS": "s"},
        )

        self.assertEqual(env, {"SYS": "s", "ONLY": "yes"})

    def test_area_override_ignores_system(self) -> None:
        manager = EnvManager()
        manager.area.override(
            {"name": "example", "author": "examplea"},
            {"EXTRA": "1"},
        )

        env = self._resolve(
            manager,
            package_env={"PKG": "p"},
            isolated=True,
            system={"SYS": "s"},
        )

        self.assertEqual(env, {"PKG": "p", "EXTRA": "1"})

    def test_area_cover_uses_only_manager_env(self) -> None:
        manager = EnvManager()
        manager.area.cover(
            {"name": "example", "author": "examplea"},
            {"ONLY": "yes"},
        )

        env = self._resolve(
            manager,
            package_env={"PKG": "p"},
            isolated=True,
            system={"SYS": "s"},
        )

        self.assertEqual(env, {"ONLY": "yes"})

    def test_version_selector_limits_rule(self) -> None:
        manager = EnvManager()
        manager.env.override(
            {"name": "example", "author": "examplea"},
            {"ALL": "1"},
        )
        manager.env.override(
            {"name": "example", "author": "examplea", "version": "1.0.0"},
            {"ONE": "1"},
        )

        same = self._resolve(manager, version="1.0.0")
        other = self._resolve(manager, version="2.0.0")

        self.assertEqual(same, {"ALL": "1", "ONE": "1"})
        self.assertEqual(other, {"ALL": "1"})

    def test_rules_apply_in_registration_order(self) -> None:
        manager = EnvManager()
        manager.env.override(
            {"name": "example", "author": "examplea"},
            {"A": "1"},
        )
        manager.env.cover(
            {"name": "example", "author": "examplea"},
            {"B": "2"},
        )
        self.assertEqual(self._resolve(manager), {"B": "2"})

        manager = EnvManager()
        manager.env.cover(
            {"name": "example", "author": "examplea"},
            {"B": "2"},
        )
        manager.env.override(
            {"name": "example", "author": "examplea"},
            {"A": "1"},
        )
        self.assertEqual(self._resolve(manager), {"A": "1", "B": "2"})

    def test_global_override_is_base_layer(self) -> None:
        manager = EnvManager()
        getattr(manager, "global").override({"GLOB": "1"})

        env = self._resolve(
            manager,
            package_env={"PKG": "p"},
            system={"SYS": "s"},
        )

        self.assertEqual(env, {"SYS": "s", "GLOB": "1", "PKG": "p"})

    def test_global_cover_replaces_system_base(self) -> None:
        manager = EnvManager()
        getattr(manager, "global").cover({"GLOB": "1"})

        env = self._resolve(
            manager,
            package_env={"PKG": "p"},
            system={"SYS": "s"},
        )

        self.assertEqual(env, {"GLOB": "1", "PKG": "p"})

    def test_global_is_ignored_by_area_package(self) -> None:
        manager = EnvManager()
        getattr(manager, "global").override({"GLOB": "1"})

        env = self._resolve(
            manager,
            package_env={"PKG": "p"},
            isolated=True,
            system={"SYS": "s"},
        )

        self.assertEqual(env, {"PKG": "p"})

    def test_global_composes_with_package_rule(self) -> None:
        manager = EnvManager()
        getattr(manager, "global").override({"GLOB": "1"})
        manager.env.cover(
            {"name": "example", "author": "examplea"},
            {"ONLY": "yes"},
        )

        env = self._resolve(
            manager,
            package_env={"PKG": "p"},
            system={"SYS": "s"},
        )

        self.assertEqual(env, {"SYS": "s", "GLOB": "1", "ONLY": "yes"})

    def test_selector_requires_name_and_author(self) -> None:
        manager = EnvManager()
        with self.assertRaises(CherryError):
            manager.env.override({"name": "example"}, {})
        with self.assertRaises(CherryError):
            manager.env.override({"author": "examplea"}, {})

    def test_no_rules_keep_legacy_behavior(self) -> None:
        manager = EnvManager()
        self.assertIsNone(self._resolve(manager, configured=False))
        self.assertEqual(
            self._resolve(manager, package_env={"PKG": "p"}, system={"SYS": "s"}),
            {"SYS": "s", "PKG": "p"},
        )
        self.assertEqual(
            self._resolve(
                manager,
                package_env={"PKG": "p"},
                isolated=True,
                system={"SYS": "s"},
            ),
            {"PKG": "p"},
        )

    def test_unmatched_package_keeps_legacy_behavior(self) -> None:
        manager = EnvManager()
        manager.env.override(
            {"name": "other", "author": "other"},
            {"OTHER": "1"},
        )
        self.assertIsNone(self._resolve(manager, configured=False))


class ChconfigEnvManagerTests(BaseCase):
    def test_load_paths_collects_envmanager(self) -> None:
        config = self.temp / "chconfig.lua"
        config.write_text(
            """
local config = { cherry_path = "home" }
envmanager.env.override({name="example", author="examplea"}, {MANAGED="yes"})
envmanager.global.cover({GLOBAL="yes"})
chconfig(config)
""",
            encoding="utf-8",
        )

        with mock.patch.dict(os.environ, {}, clear=True):
            paths = load_paths(config, create=False)

        self.assertEqual(paths.root, (self.temp / "home").resolve())
        rules = paths.envmanager.package_rules
        self.assertEqual(len(rules), 1)
        self.assertEqual(rules[0].selector.name, "example")
        self.assertEqual(rules[0].selector.author, "examplea")
        self.assertIsNone(rules[0].selector.version)
        self.assertEqual(rules[0].env, {"MANAGED": "yes"})
        self.assertEqual(len(paths.envmanager.global_ops), 1)


class PacknameTests(BaseCase):
    def _packname(self, text: str) -> dict[str, str]:
        captured: dict[str, str] = {}

        def capture(value: object) -> None:
            captured.update(table_to_dict(value))

        script = self.temp / "packname.lua"
        script.write_text("capture(packname(TARGET))", encoding="utf-8")
        run_script(script, globals_={"capture": capture, "TARGET": text})
        return captured

    def test_without_version(self) -> None:
        self.assertEqual(
            self._packname("example@tool"),
            {"name": "tool", "author": "example"},
        )

    def test_with_version(self) -> None:
        self.assertEqual(
            self._packname("example@tool:v6.7"),
            {"name": "tool", "author": "example", "version": "v6.7"},
        )

    def test_spaces_are_trimmed(self) -> None:
        self.assertEqual(
            self._packname("  example @ tool : v6.7  "),
            {"name": "tool", "author": "example", "version": "v6.7"},
        )

    def test_requires_author_and_name(self) -> None:
        for text in ("tool", "tool:1.0", "@example", "@example:1.0"):
            with self.subTest(text=text):
                with self.assertRaises(CherryError):
                    self._packname(text)

    def test_envmanager_accepts_packname(self) -> None:
        config = self.temp / "chconfig.lua"
        config.write_text(
            """
local config = { cherry_path = "home" }
envmanager.env.override(packname("examplea@example"), {MANAGED="yes"})
chconfig(config)
""",
            encoding="utf-8",
        )

        with mock.patch.dict(os.environ, {}, clear=True):
            paths = load_paths(config, create=False)

        rule = paths.envmanager.package_rules[0]
        self.assertEqual(rule.selector.name, "example")
        self.assertEqual(rule.selector.author, "examplea")
        self.assertIsNone(rule.selector.version)
        self.assertEqual(rule.env, {"MANAGED": "yes"})


class CliFlagTests(unittest.TestCase):
    def test_extract_force_area(self) -> None:
        self.assertEqual(
            _extract_env_flags(["run", "--force-area", "example"]),
            (["run", "example"], False, True),
        )
        self.assertEqual(
            _extract_env_flags(["-area", "run", "example"]),
            (["run", "example"], False, True),
        )

    def test_extract_force_env(self) -> None:
        self.assertEqual(
            _extract_env_flags(["run", "--force-env", "example"]),
            (["run", "example"], False, False),
        )
        self.assertEqual(
            _extract_env_flags(["-env", "run", "example"]),
            (["run", "example"], False, False),
        )

    def test_extract_no_env_without_force(self) -> None:
        self.assertEqual(
            _extract_env_flags(["run", "--no-env", "example"]),
            (["run", "example"], True, None),
        )

    def test_flags_after_package_are_forwarded(self) -> None:
        self.assertEqual(
            _extract_env_flags(["run", "example", "--no-env"]),
            (["run", "example", "--no-env"], False, None),
        )
        self.assertEqual(
            _extract_env_flags(["run", "example", "--force-area", "-area"]),
            (["run", "example", "--force-area", "-area"], False, None),
        )
        self.assertEqual(
            _extract_env_flags(["exec", "example", "tool.exe", "--force-env"]),
            (["exec", "example", "tool.exe", "--force-env"], False, None),
        )

    def test_conflicting_force_flags_rejected(self) -> None:
        with self.assertRaises(CherryError):
            _extract_env_flags(["run", "-area", "-env", "example"])

    def test_conflicting_flags_after_package_are_forwarded(self) -> None:
        self.assertEqual(
            _extract_env_flags(["run", "example", "-area", "-env"]),
            (["run", "example", "-area", "-env"], False, None),
        )

    def test_main_passes_force_area_to_run(self) -> None:
        package = object()
        manager = object()
        paths = mock.Mock()
        paths.envmanager = manager
        with (
            mock.patch("cherry.cli.load_paths", return_value=paths),
            mock.patch("cherry.cli.resolve_one", return_value=package),
            mock.patch("cherry.cli.run_package", return_value=0) as run,
        ):
            code = cli_main(["run", "--force-area", "example"])

        self.assertEqual(code, 0)
        run.assert_called_once_with(
            package,
            [],
            no_env=False,
            force_isolated=True,
            envmanager=manager,
        )

    def test_main_passes_package_flags_to_run(self) -> None:
        package = object()
        manager = object()
        paths = mock.Mock()
        paths.envmanager = manager
        with (
            mock.patch("cherry.cli.load_paths", return_value=paths),
            mock.patch("cherry.cli.resolve_one", return_value=package),
            mock.patch("cherry.cli.run_package", return_value=0) as run,
        ):
            code = cli_main(["run", "example", "--no-env"])

        self.assertEqual(code, 0)
        run.assert_called_once_with(
            package,
            ["--no-env"],
            no_env=False,
            force_isolated=None,
            envmanager=manager,
        )

    def test_main_rejects_conflicting_force_flags(self) -> None:
        output = io.StringIO()
        with redirect_stderr(output):
            code = cli_main(["run", "-area", "-env", "example"])

        self.assertEqual(code, 1)
        self.assertIn("--force-area 与 --force-env 不能同时使用", output.getvalue())


if __name__ == "__main__":
    unittest.main()
