# cherry

cherry 是一个软件包管理器：使用 `manifest.json` 描述包，使用 `install.lua` 控制安装过程，使用 `env.lua` 管理运行环境。已安装的软件包存放在 `cherry_path` 指定的根目录下（默认 `~/cherry`）。

## 安装依赖

```powershell
python -m pip install -r requirements.txt
```

- `lupa`：运行 `install.lua` / `env.lua` / `chconfig.lua` 所需
- `littledl`：`install.lua` 中 `dl()` 使用

## 本地运行

```powershell
python cherry/cli.py --help
python cherry/cli.py install example.zip
```

## 打包（Windows 示例）

```powershell
python -m pip install pyinstaller
pyinstaller -D -c -n cherry -y --clean -p . --collect-binaries lupa --hidden-import lupa.lua54 --distpath dist --workpath build\pyinstaller --specpath build\pyinstaller cherry\__main__.py
```

## 软件包结构

软件包为 `.zip` 或 `.chy`（在 zip 头前追加魔数字节 `63 68 79`）。

包根目录至少包含：

```text
example.zip
├── manifest.json
├── install.lua
└── softwares/
    └── win_amd64/
        ├── main.bat
        └── tool.bat
```

安装流程：解压到 `cache/<sha256>@<时间戳>/`，执行 `install.lua`，然后由 `install()` 将包根目录普通文件与 `software/` 目录安装到 store。

### manifest.json

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `name` | 是 | 软件名 |
| `author` | 是 | 作者名 |
| `version` | 是 | 版本号（展示用） |
| `vcode` | 是 | 数字版本号，越大越新 |
| `desc` | 否 | 描述，默认空字符串 |
| `readme` | 否 | 与 `manifest.json` 同目录的文件名 |
| `license` | 否 | 与 `manifest.json` 同目录的文件名 |

约束：`name`/`author`/`version` 不能为空，且不能包含路径分隔符、`:`、`@`、NUL 或为 `.`/`..`；`readme`/`license` 只能是同目录文件名；同一 `author@name` 下 `version`、`vcode` 不可冲突。

### install.lua

可用函数：`dl(url)`、`unzip(file)`、`push(folder)`、`copy(source, dest)`、`runshell(command)`、`packer(candidate)`、`install()`、`pyeval(expr)`、`packname(text)`。

示例：

```lua
local system = pyeval("get_system_info()")
if system ~= "win_amd64" then
    print("Only supports win_amd64")
else
    packer("win_amd64")
    install()
end
```

### env.lua（可选）

- `envconfig(table)`：在系统环境变量基础上叠加
- `areaconfig(table)`：忽略系统环境，使用脚本中的变量（最后一次调用生效）
- `main(path)`：主程序相对 `software/` 的路径
- `software()`：返回 `software/` 绝对路径

运行参数（必须写在软件包名之前）：

- `--no-env` / `-nenv`：忽略 `env.lua` 的环境配置结果，但仍解析 `main`；`chconfig.lua` 中的 `envmanager` 仍生效
- `--force-area` / `-area`：强制按 `areaconfig` 语义
- `--force-env` / `-env`：强制按 `envconfig` 语义，不可同时使用

## 配置：chconfig.lua

首次运行会在用户 HOME 创建 `~/chconfig.lua`，可用 `chconfig{...}` 提交配置，`pyeval` 求值 Python 表达式。`cherry_path` 为根目录，默认 `~/cherry`。

## 常用命令

```powershell
cherry install example.zip
cherry run example
cherry run example --help
cherry shell example echo hello
cherry exec example bin/tool.exe --version
cherry list
cherry list search example
cherry info example --readme
cherry uninstall example
cherry clean
```

说明：`run`/`exec`/`shell` 的 cherry 选项必须写在软件包名之前；`uninstall` 会在删除前执行包内可选的 `uninstall.lua`（若存在）。

## 开发

```powershell
python -m unittest discover -s test
```