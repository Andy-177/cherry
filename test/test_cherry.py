"""cherry 的核心行为测试（无需额外依赖，直接 ``python -m unittest``）。"""

from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from cherry import dkb  # noqa: E402
from cherry.config import CherryPaths  # noqa: E402
from cherry.devbox import devbox  # noqa: E402
from cherry.errors import InstallError, ManifestError, PackageError, StoreError  # noqa: E402
from cherry.execute import exec_program, run as run_package, shell as shell_package  # noqa: E402
from cherry.installer import install_package  # noqa: E402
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
        files["env.lua"] = ENV_LUA.encode("utf-8")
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

    def test_uninstall(self) -> None:
        self.install(make_package(self.temp, manifest()))
        packages = resolve_many(self.paths, parse_ref("example"))
        uninstall(self.paths, packages)
        self.assertEqual(installed_packages(self.paths), [])
        self.assertFalse((self.paths.store / "examplea").exists())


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


if __name__ == "__main__":
    unittest.main()
