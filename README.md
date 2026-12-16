# cherry

一个面向软件分发与本地安装的包管理器：用 `manifest.json` 描述软件包，用 `install.lua` 在安装阶段准备 `software/` 并完成安装，用 `env.lua`（可选）为运行时配置环境变量与主程序入口。已安装包存放在 `cherry_path`（默认 `~/cherry`）下的 `store/` 中，安装时的解包与中间产物在 `cache/` 中。

> 说明：本项目已不再内置 devkit / devbox / 配方执行（`dkrun`）。安装逻辑由 cherry 自身在 `install.lua` 中提供的少量函数完成。

## 运行要求

- Python **3.10+**（仓库内以 3.13 环境验证为主）
- 依赖（见 `requirements.txt`）：
  - `lupa==2.8`：执行 `install.lua` / `env.lua` / `chconfig.lua`
  - `littledl==1.0.0`：`install.lua` 中 `dl()` 使用

安装依赖：

```powershell
python -m pip install -r requirements.txt
```

## 快速开始

### 裸脚本方式（无需安装为模块）

```powershell
python cherry/cli.py --version
python cherry/cli.py install example.zip
python cherry/cli.py run example
```

模块方式启动同一套源码：

```powershell
python -m cherry --version
python -m cherry install example.zip
```

### 打包为独立可执行文件（Windows，可选）

PyInstaller 不写入 `requirements.txt`，建议在虚拟环境中安装：

```powershell
python -m venv venv
venv\Scripts\pip.exe install -r requirements.txt
venv\Scripts\pip.exe install pyinstaller
```

在仓库根目录执行（产物在 `dist\cherry\`）：

```powershell
pyinstaller -D -c -n cherry -y --clean -p . --collect-binaries lupa --hidden-import lupa.lua54 --distpath dist --workpath build\pyinstaller --specpath build\pyinstaller cherry\__main__.py
```

说明：

- `-D` 为多文件目录，启动较快；若改为 `-F` 会生成单文件，但首次启动需解压，较慢。
- 入口为 `cherry\__main__.py`（内部调用 `cherry.cli.main`）。不要直接将带相对导入的 `cherry\cli.py` 作为 PyInstaller 顶层入口。
- `lupa` 需要收集二进制并显式隐藏导入 `lupa.lua54`（以实际打包环境为准）。

打包后示例：

```powershell
dist\cherry\cherry.exe --version
dist\cherry\cherry.exe install example.zip
dist\cherry\cherry.exe run example
```

## 配置：`chconfig.lua`

首次运行时，若未设置环境变量覆盖，cherry 会在用户目录下创建 `~/chconfig.lua`（路径可通过 `CHERRY_CONFIG` 指定）。示例（按实际生成内容为准）：

```lua
chconfig({
  cherry_path = pyeval("str(__import__('pathlib').Path.home() / 'cherry')"),
})
```

要点：

- `cherry_path`：软件库根目录，默认 `~/cherry`。根目录下包含 `store/`（已安装包）与 `cache/`（安装解包缓存）。
- 脚本中可使用 `pyeval(expr)` 求值 Python 表达式。
- 可配置 `envmanager`（用于在不修改包内 `env.lua` 的情况下叠加/覆盖运行环境；具体字段以 `cherry/envmanager.py` 及测试为准）。

环境变量覆盖（可选）：

- `CHERRY_PATH`：直接指定根目录（优先级高于配置文件中的 `cherry_path`，具体行为以 `cherry/config.py` 实现为准）。
- `CHERRY_CONFIG`：指定 `chconfig.lua` 路径。

## 软件包格式

- 支持扩展名：`.zip`、`.chy`。
- `.chy` 本质是在 zip 文件头前追加魔数字节 `63 68 79`（cherry 会按该格式识别/处理）。

### 包目录结构（典型）

```text
example.zip
├── manifest.json
├── install.lua
├── env.lua            # 可选
├── uninstall.lua      # 可选（卸载前执行）
├── readme.txt         # 可选，由 manifest 引用
├── License.txt        # 可选，由 manifest 引用
└── softwares/
    └── win_amd64/
        ├── main.bat
        └── tool.bat
```

安装流程概览：

1. 校验并读取 `manifest.json`。
2. 解压到 `cache/<sha256>@<时间戳>/`（目录名与实现一致）。
3. 执行 `install.lua`；脚本通过提供的函数准备 `software/`（或直接准备），最终必须调用 `install()`。
4. 将结果安装到 `store/<author>/<name>/<version>/`。

## `manifest.json`

| 字段 | 必填 | 类型 | 说明 |
| --- | --- | --- | --- |
| `name` | 是 | string | 软件名 |
| `author` | 是 | string | 作者名 |
| `version` | 是 | string | 版本号（展示用） |
| `vcode` | 是 | int | 数字版本号，越大越新，用于比较新旧 |
| `desc` | 否 | string | 描述，默认空字符串 |
| `readme` | 否 | string / null | 与 `manifest.json` 同目录的文件名 |
| `license` | 否 | string / null | 与 `manifest.json` 同目录的文件名 |

约束（以实现校验为准）：

- `name`、`author`、`version` 不能为空，且不能包含路径分隔符、`:`、`@`、NUL，或为 `.` / `..`。
- `readme`、`license` 只能是同目录文件名，不能是子目录路径。
- 同一 `author@name` 下，`version` 与 `vcode` 不应冲突。

安装后写入 store 的 `manifest.json` 为包内原样复制（不注入额外字段）。

## `install.lua`（安装阶段）

在解包后的包根目录执行。可用函数（以 `cherry/installer.py`、`cherry/install_tools.py` 为准）：

| 函数 | 说明 |
| --- | --- |
| `dl(url)` | 下载到包内 `cache/`，返回本地路径 |
| `unzip(file)` | 解压 `cache/` 下的 zip，返回解压目录 |
| `push(folder)` | 将 `cache/` 下文件夹复制到 `softwares/` |
| `copy(source, dest)` | 将 `cache/` 下内容复制到 `softwares/<dest>/...` |
| `runshell(command)` | 在 `cache/` 中执行一条 shell 命令（可传表或字符串） |
| `packer(candidate)` | 清空 `software/`，用 `softwares/<candidate>/` 填充 |
| `install()` | 安装到 store（必须调用且应在成功路径调用一次） |
| `pyeval(expr)` | 求值 Python 表达式（常用于 `get_system_info()`） |
| `packname(text)` | 解析 `作者名@软件名[:版本号]` 为 Lua 表 |

示例：按系统选择候选目录并安装

```lua
local system = pyeval("get_system_info()")
if system ~= "win_amd64" then
  print("Only supports " .. system)
else
  packer("win_amd64")
  install()
end
```

也可以不使用 `packer()`，直接在包根目录准备好 `software/` 后调用 `install()`。

## `env.lua`（运行环境，可选）

用于描述运行时环境与主程序。常见写法：

```lua
local env = {
  CHERRY_TEST = "yes",
}
envconfig(env)
main("main.bat")
```

可用接口（以 `cherry/env.py` 为准）：

- `envconfig(table)`：在系统环境变量基础上叠加
- `areaconfig(table)`：忽略系统环境变量，使用脚本中的变量；同一脚本中**最后一次调用**生效
- `main(path)`：主程序相对于 `software/` 的路径
- `software()`：返回 `software/` 的绝对路径
- `runshell(command[, cwd])`：执行一条 shell 命令（可传表或字符串）；默认在包的 `software/` 目录里运行。`cwd` 只能是基于 `software/` 的相对路径，绝对路径或越过 `software/` 的路径会被拒绝。命令或 `cwd` 出错会让运行失败。

`env.lua` 里的 `runshell` 适合做启动前准备，例如先生成配置再运行主程序：

```lua
runshell({"tools\\setup.bat", "init"})
main("main.bat")
```

运行时参数（作用于 `run` / `exec` / `shell`）：

- `--no-env` / `-nenv`：忽略 `env.lua` 的环境配置结果，但仍解析 `main`；`chconfig.lua` 中的 `envmanager` 仍生效。**这些选项必须写在软件包名之前**，包名之后的参数原样传给目标程序或 shell。
- `--force-area` / `-area`：强制按 `areaconfig` 语义处理环境
- `--force-env` / `-env`：强制按 `envconfig` 语义处理环境；不可与 `-area` 同时使用

## `uninstall.lua`（可选）

放在包根目录，卸载前执行。可用能力（以 `cherry/uninstaller.py` 为准）：

- `pyeval(expr)`
- `runshell(cwd, command)`：需显式传入工作目录；`cwd` 不存在或命令失败会导致卸载失败并保留包。

## 命令行

### 运行与执行

- `cherry run <包> [参数...]`：运行由 `env.lua` 的 `main()` 指定的主程序（若存在）
- `cherry exec <包> <程序相对software路径> [参数...]`：在包环境下执行 `software/` 下的程序
- `cherry shell <包> 命令...`（别名 `sh`）：在包的 `software/` 目录下执行 shell 命令

包名形式（以 `cherry/store.py` 的解析规则为准）：`name`、`name:version`、`author@name`、`author@name:version`。未指定版本时通常选择满足条件的最新版本（具体以实现为准）。

### 其他命令

- `cherry install <文件.zip|.chy>`：安装软件包；可用 `-y` / `-n` 非交互确认
- `cherry uninstall <包>`：卸载；可用 `-y` / `-n`；卸载前执行可选 `uninstall.lua`
- `cherry list`：列出已安装包；`cherry list search <关键词>` 搜索；`-ninfo` / `--no-info` 可减少信息输出
- `cherry info <包> [--readme|--license]`：查看已安装包信息
- `cherry cat <包文件> [--readme|--license]`：查看未安装包文件中的信息
- `cherry clean`：清理 `cache/` 中的缓存目录（以当前实现行为为准）
- `cherry --version`：显示版本

## 目录布局（运行时）

默认根目录 `~/cherry` 下：

- `store/`：已安装的软件包
- `cache/`：安装过程中的解包与临时目录

可通过 `CHERRY_PATH`、`CHERRY_CONFIG` 或 `chconfig.lua` 调整（以 `cherry/config.py` 为准）。

## 开发

```powershell
python -m unittest discover -s test
```

若在虚拟环境中运行，请确保已安装 `requirements.txt` 中的依赖（尤其是 `lupa`）。

## 相关文件

- 命令行入口：`cherry/cli.py`
- 配置与路径：`cherry/config.py`
- 安装流程：`cherry/installer.py`、`cherry/install_tools.py`
- 环境加载：`cherry/env.py`、`cherry/envmanager.py`
- 包解析与 store：`cherry/store.py`
- 详细说明（中文）：`cherry包管理器.txt`
