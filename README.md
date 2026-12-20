# cherry

cherry 是一个面向“分发 + 本地安装 + 按包运行”的软件包管理器。

它的核心思路很简单：

- 用 `manifest.json` 描述包信息（名字、作者、版本等）
- 用 `install.lua` 决定如何把下载/解压后的内容整理成可运行的 `software/`
- 用 `env.lua`（可选）决定运行时环境变量和主程序入口
- 安装后的包放在本地 store 里，之后可以用 `cherry run/exec/shell` 在对应环境中运行

> 本项目已不再内置 devkit / devbox / 配方执行（`dkrun`）。安装阶段可用的能力由 cherry 自己提供（见下文 `install.lua`）。

## 适合什么场景

- 你想把一个程序（或一组文件）打成包，分发给别人一键安装
- 同一软件需要按平台/架构选择不同目录（如 `win_amd64` / `linux_amd64`）
- 运行程序前需要设置环境变量、或先执行一些准备命令
- 希望把软件安装到统一目录（store），而不是散落在系统各处

## 运行要求

- Python **3.10+**（仓库主要在 3.13 环境验证）
- 依赖（见 `requirements.txt`）：
  - `lupa==2.8`：执行 `install.lua` / `env.lua` / `chconfig.lua`
  - `littledl==1.0.0`：`install.lua` 中的 `dl()` 下载函数

安装依赖：

```powershell
python -m pip install -r requirements.txt
```

## 快速开始（新手）

### 1. 直接运行源码（无需安装成 Python 包）

```powershell
python cherry/cli.py --version
python cherry/cli.py install .\example.zip
python cherry/cli.py run example
```

也可以用模块方式启动同一套源码：

```powershell
python -m cherry --version
python -m cherry install .\example.zip
python -m cherry run example
```

### 2. 一个最小可安装包长什么样

包内至少要有：

- `manifest.json`
- `install.lua`
- 一个可被 `install()` 安装的 `software/` 目录（或者在 `install.lua` 里用 `packer()` 生成它）

示例结构：

```text
example.zip
├── manifest.json
├── install.lua
├── env.lua              # 可选，给 run 提供主程序/环境变量
├── uninstall.lua        # 可选，卸载前执行
├── readme.txt           # 可选，manifest.readme 指向它
├── License.txt          # 可选，manifest.license 指向它
└── softwares/
    └── win_amd64/
        ├── main.bat
        └── tool.bat
```

### 3. 安装时会发生什么

执行 `cherry install 包文件.zip` 时，cherry 会：

1. 读取并校验 `manifest.json`
2. 显示 `desc` 和 `readme`（如果有），询问是否继续安装（`y/n`）
3. 显示许可证内容（如果有），询问是否同意许可（`y/n`）
4. 把包解压到 `cache/<sha256>@<时间戳>/`
5. 在解包目录中执行 `install.lua`
6. `install.lua` 必须调用 `install()`，cherry 才会把结果写入 store
7. 安装成功后，包位于 `store/<author>/<name>/<version>/`

如果你不想交互确认，可以用：

```powershell
cherry install .\example.zip -y   # 自动确认安装与许可
cherry install .\example.zip -n   # 自动取消
```

### 4. 打包成独立可执行文件（Windows，可选，PyInstaller）

如果你不想让用户安装 Python 环境，可以用 PyInstaller 把 cherry 打包成 `exe`。

> PyInstaller 不在 `requirements.txt` 里，请单独安装。建议在虚拟环境中打包，避免把无关包打进去。

#### 4.1 准备环境

```powershell
python -m venv venv
venv\Scripts\python.exe -m pip install -U pip
venv\Scripts\pip.exe install -r requirements.txt
venv\Scripts\pip.exe install pyinstaller
```

#### 4.2 在仓库根目录执行打包命令

```powershell
venv\Scripts\pyinstaller.exe -D -c -n cherry -y --clean ^
  -p . ^
  --collect-binaries lupa ^
  --hidden-import lupa.lua54 ^
  --distpath dist ^
  --workpath build\pyinstaller ^
  --specpath build\pyinstaller ^
  cherry\__main__.py
```

如果你使用 PowerShell，不支持 `^` 续行，可以写成一行：

```powershell
venv\Scripts\pyinstaller.exe -D -c -n cherry -y --clean -p . --collect-binaries lupa --hidden-import lupa.lua54 --distpath dist --workpath build\pyinstaller --specpath build\pyinstaller cherry\__main__.py
```

打包完成后，产物在：

```text
dist\cherry\cherry.exe
```

#### 4.3 打包后运行示例

```powershell
dist\cherry\cherry.exe --version
dist\cherry\cherry.exe install .\example.zip
dist\cherry\cherry.exe run example
```

#### 4.4 参数说明（为什么这样写）

- `-D`：生成目录版（onedir）。启动快，推荐。
- `-F`：可改成单文件版（onefile），但启动时会先解压到临时目录，通常更慢。
- `-c`：控制台程序（保留命令行输出）。
- `-n cherry`：输出程序名。
- `-p .`：把仓库根目录加入导入路径，确保能正确找到 `cherry` 包。
- `--collect-binaries lupa`：收集 `lupa` 的二进制文件（Lua 运行时相关）。
- `--hidden-import lupa.lua54`：显式包含 `lupa` 的 Lua 后端模块（按你环境中的实际后端调整；常见为 `lupa.lua54`）。
- `cherry\__main__.py`：入口文件。**不要**把带相对导入的 `cherry\cli.py` 直接作为 PyInstaller 入口。

#### 4.5 常见问题

- **打包后运行报 `No module named 'lupa.lua54'`**：确认打包环境里安装的是同一套 `lupa`，并检查隐藏导入名是否匹配（可先在打包环境里 `python -c "import lupa.lua54"` 验证）。
- **打包后缺少依赖**：确认是用虚拟环境里的 `pyinstaller`/`python` 打包，并且已安装 `requirements.txt`。
- **想发给别人用**：发整个 `dist\cherry\` 目录（目录版），不要只发 `cherry.exe`。

## 命令行（CLI）详解

### 总览

```text
cherry --version

cherry install <包文件.zip|.chy> [-y|-n]
cherry uninstall <包名> [-y|-n]
cherry list [search <关键词>] [-ninfo|--no-info]
cherry info <包名> [--readme|--license]
cherry cat <包文件.zip|.chy> [--readme|--license]
cherry clean

cherry run <包名> [传给主程序的参数...]
cherry exec <包名> <程序相对software路径> [传给程序的参数...]
cherry shell <包名> <shell命令...>
cherry sh <包名> <shell命令...>   # shell 的别名
```

### 包名怎么写（`<包名>`）

支持以下形式（以 `cherry/store.py` / `cherry/refs.py` 为准）：

- `name`
- `name:version`
- `author@name`
- `author@name:version`

示例：

```powershell
cherry run example
cherry run example:1.0.0
cherry run demo@example
cherry run demo@example:1.0.0
```

解析规则（重要）：

- 不写版本时，会在匹配结果中选择 **`vcode` 最新** 的版本
- 只写 `name` 且多个作者都有同名包时，会报“有多个匹配”，需要写成 `author@name`
- 写了版本但仍匹配到多个结果时，也会报歧义错误
- `@author` 这种形式**不能**用于 `run/exec/shell/info/uninstall` 的包定位（它用于搜索场景）

### `install`：安装包

```powershell
cherry install .\example.zip
cherry install .\example.chy -y
```

- 支持 `.zip` 和 `.chy`
- 安装前会显示描述/readme，并要求确认
- 会显示许可证并要求确认（没有许可证时显示 `No License`）
- 同一 `author@name` 下：
  - `version` 重复会拒绝安装
  - `vcode` 重复也会拒绝安装

### `run`：运行包的主程序

```powershell
cherry run example
cherry run example --port 8080
```

- `run` 会读取包内 `env.lua` 的 `main("...")`
- 程序在包的 `software/` 目录下启动
- 如果包没有 `env.lua` 或没有设置 `main(...)`，会报错
- 传给目标程序的参数写在包名后面，会原样传过去

### `exec`：运行 `software/` 下指定程序

```powershell
cherry exec example tool.bat --help
cherry exec example bin/tool.exe --version
```

- 第一个参数是包名
- 第二个参数是**相对于 `software/` 的程序路径**（也支持绝对路径/存在的路径解析，按实现）
- 后面的参数原样传给该程序

### `shell` / `sh`：在包的 `software/` 目录执行 shell 命令

```powershell
cherry shell example echo hello
cherry sh example dir
```

- 命令在包的 `software/` 目录中执行
- 使用系统 shell（`shell=True`）
- 包名后面的内容会作为命令传入

### `list`：列出/搜索已安装包

```powershell
cherry list
cherry list search example
cherry list search @demo
cherry list example -ninfo
```

- `cherry list`：列出全部已安装包
- `cherry list search <关键词>`：按关键词搜索
- 也可以直接 `cherry list <关键词>`（不写 `search` 也会当作查询）
- 搜索支持：
  - 普通关键词：匹配 `name` / `author` / `author@name` / `author@name:version`
  - `@作者名`：按作者过滤
- `-ninfo` / `--no-info`：不显示描述（`desc`）

### `info`：查看已安装包信息

```powershell
cherry info example
cherry info example --readme
cherry info example --license
```

- 默认输出：`desc` + 分隔线 + `readme`（若有）
- `--readme`：只输出 readme（没有则显示 `No Readme`）
- `--license`：只输出许可证（没有则显示 `No License`）

### `cat`：查看未安装包文件的信息

```powershell
cherry cat .\example.zip
cherry cat .\example.chy --readme
cherry cat .\example.chy --license
```

- 用于在安装前查看包里的 `manifest/readme/license`

### `uninstall`：卸载包

```powershell
cherry uninstall example
cherry uninstall demo@example:1.0.0 -y
```

- 会先解析包名并找到匹配的已安装版本
- 询问确认（可用 `-y/-n`）
- 如果包里有 `uninstall.lua`，会在删除目录前执行
- 卸载后若作者/软件名目录空了，会尝试清理空目录

### `clean`：清理缓存

```powershell
cherry clean
```

- 删除 `cache/` 下的缓存子目录（安装解压产生的临时目录）
- 不会删除 `cache/` 下的普通文件
- 某个缓存目录删除失败时会继续尝试其它目录，并返回错误

## 运行环境参数（`run` / `exec` / `shell`）

这些参数是 **cherry 自己的参数**，必须写在“包名”前面：

```powershell
cherry run -nenv example --help
cherry run --force-area example
cherry run --force-env example
```

可用参数：

- `--no-env` / `-nenv`
  - 忽略 `env.lua` 里 `envconfig/areaconfig` 产生的环境变量
  - 但仍然会读取 `env.lua` 中的 `main(...)`（所以 `run` 还能知道主程序）
  - `chconfig.lua` 中的 `envmanager` 仍然生效
- `--force-area` / `-area`
  - 强制按 `areaconfig` 语义处理环境（隔离系统环境）
- `--force-env` / `-env`
  - 强制按 `envconfig` 语义处理环境（在系统环境基础上叠加）
- `--force-area` 与 `--force-env` 不能同时使用

注意：写在“包名后面”的 `--no-env` / `--force-area` / `--force-env` 不会被 cherry 吃掉，而是会当作目标程序/命令的参数传下去。

## 配置文件：`chconfig.lua`

cherry 默认使用用户目录下的 `~/chconfig.lua`（可用 `CHERRY_CONFIG` 改位置）。

首次运行（且未设置 `CHERRY_PATH`）时，如果配置文件不存在，cherry 会自动创建一个默认配置：

```lua
local config = {
    cherry_path = pyeval("__import__('pathlib').Path.home() / 'cherry'")
}
chconfig(config)
```

### `chconfig.lua` 能做什么

- 通过 `chconfig({...})` 提交配置
- 通过 `pyeval(expr)` 执行 Python 表达式（用于计算路径等，`pyeval`/`packname`/`print` 为通用 Lua API）
- 通过 `envmanager` 配置运行环境规则（见下文）

### `cherry_path`（软件库根目录）

- 默认：`~/cherry`
- 该目录下会包含：
  - `store/`：已安装软件包
  - `cache/`：安装解压/下载等临时缓存

### 环境变量覆盖（优先级）

- `CHERRY_PATH`
  - 直接指定根目录
  - 设置后会**直接使用该目录**，不会读取/创建 `chconfig.lua`
- `CHERRY_CONFIG`
  - 指定 `chconfig.lua` 的路径

## 软件包格式（.zip / .chy）

### 支持的格式

- `.zip`：普通 zip 包
- `.chy`：本质是 zip，但在文件头前多了 3 个字节魔数 `63 68 79`（ASCII `chy`）

### 包内路径规则

- `manifest.json` 必须能在包根目录被找到
- 允许包内容被包在单一顶层目录里（cherry 会自动识别）
- `manifest.json` 中的 `readme` / `license` 只能是**与 manifest 同目录的文件名**，不能写子目录路径

## `manifest.json` 详解

示例：

```json
{
  "name": "example",
  "author": "demo",
  "version": "1.0.0",
  "vcode": 1,
  "desc": "示例软件包",
  "readme": "readme.txt",
  "license": "License.txt"
}
```

字段说明：

| 字段 | 必填 | 类型 | 说明 |
| --- | --- | --- | --- |
| `name` | 是 | string | 软件名 |
| `author` | 是 | string | 作者名 |
| `version` | 是 | string | 版本号（展示用、目录名用） |
| `vcode` | 是 | int | 数字版本号，**比较新旧只看它**（越大越新） |
| `desc` | 否 | string | 描述，默认空字符串 |
| `readme` | 否 | string/null | 同目录文件名 |
| `license` | 否 | string/null | 同目录文件名 |

校验规则（常见报错原因）：

- `name` / `author` / `version` 必须是非空字符串
- `name` / `author` / `version` 不能包含路径分隔符、`:`、`@`、NUL，且不能是 `.` / `..`
- `vcode` 必须是整数（不能是字符串、布尔值）
- `readme` / `license` 如果写了，必须是包根（manifest 同级）里的文件名
- 同一 `author@name` 下，`version` 不能重复，`vcode` 也不能重复

## Lua 脚本通用 API

以下函数在 cherry 执行的 Lua 脚本中都可用（`install.lua` / `env.lua` / `uninstall.lua` / `chconfig.lua`）：

| 函数 | 作用 | 说明 |
| --- | --- | --- |
| `pyeval(expr)` | 执行 Python 表达式 | 在受控命名空间中求值，可用于获取系统信息、路径等 |
| `packname(text)` | 解析包名 | 输入 `"author@name[:version]"`，返回 Lua 表（`author`/`name`/`version`） |
| `print(...)` | 输出日志 | 参数会转为字符串并用制表符拼接输出 |

> 说明：`runshell` 不是通用同签名函数；它在 `install.lua` / `env.lua` / `uninstall.lua` 中都存在，但参数和工作目录规则不同（见下文各节）。

## `install.lua` 详解（安装阶段）

`install.lua` 在“解包后的包根目录”执行。你可以在这里下载依赖、解压、挑选平台目录、整理 `software/`，最后调用 `install()`。

### 可用函数（install.lua 专属/重点）

| 函数 | 作用 | 说明 |
| --- | --- | --- |
| `dl(url)` | 下载文件 | 下载到包内 `cache/`，返回本地路径（字符串） |
| `unzip(file)` | 解压 zip | 解压 `cache/` 下的 zip，返回解压目录 |
| `push(folder)` | 复制目录到 `softwares/` | 从 `cache/` 复制文件夹到 `softwares/` |
| `copy(source, dest)` | 复制文件/目录到 `softwares/<dest>/...` | `source` 来自 `cache/`；`dest` 是 `softwares/` 下的相对目标目录 |
| `runshell(command)` | 执行命令 | 在包内 `cache/` 目录执行；命令可传字符串或字符串数组 |
| `packer(candidate)` | 生成 `software/` | 清空 `software/`，用 `softwares/<candidate>/` 内容填充 |
| `install()` | 安装进 store | 必须调用；会把根目录文件 + `software/` 写入 store |

通用函数（`pyeval` / `packname` / `print`）也可在 `install.lua` 中使用，见上文“Lua 脚本通用 API”。

### `install.lua` 执行目录与文件约定

- `dl/unzip/push/copy/runshell` 操作的是“解包后的包根目录”下的：
  - `cache/`（下载/解压中间产物）
  - `softwares/`（候选软件目录）
- `packer(candidate)` 会把 `softwares/<candidate>` 复制成 `software/`
- `install()` 会把以下内容复制到 store：
  - 包根目录下的普通文件（如 `manifest.json`、`install.lua`、`env.lua`、`readme.txt` 等）
  - `software/` 目录（必须存在）
- `install()` 不会把 `softwares/` 复制进 store（它只是安装阶段的中间目录）

### 示例 1：按系统选择目录

```lua
local system = pyeval("get_system_info()")

if system ~= "win_amd64" then
  print("Only supports win_amd64, current: " .. system)
  error("unsupported platform")
end

packer("win_amd64")
install()
```

### 示例 2：下载 + 解压 + 复制 + 安装

```lua
local zip_path = dl("https://example.com/tool.zip")
local dir = unzip("tool.zip")          -- 也可以传 dl() 返回的路径
copy("tool/bin", "win_amd64/bin")      -- 从 cache/ 复制到 softwares/win_amd64/bin/
packer("win_amd64")
install()
```

### `runshell(command)`（install.lua 里）

- 工作目录：包内 `cache/`
- 参数：字符串，或 `{ "echo", "hello" }` 这种一层数组
- 执行前会打印工作目录和命令
- 命令退出码非 0 会直接报错并中止安装

示例：

```lua
runshell({"echo", "hello"})
runshell("python -V")
```

### `packname(text)`

```lua
local p = packname("demo@example:1.2.3")
print(p.author)   -- demo
print(p.name)     -- example
print(p.version)  -- 1.2.3
```

`packname` 必须至少包含 `author@name`，只写 `name` 会报错。

## `env.lua` 详解（运行阶段，可选）

`env.lua` 用于告诉 cherry：

- 运行时环境变量怎么配（`envconfig` / `areaconfig`）
- 主程序是什么（`main`）
- （可选）启动前要不要先执行一些命令（`runshell`）

### 示例

```lua
local env = {
  CHERRY_TEST = "yes",
  APP_HOME = software(), -- software() 返回当前包 software/ 的绝对路径
}

envconfig(env)
main("main.bat")
```

### 可用函数

通用函数 `pyeval` / `packname` / `print` 也可使用（见“Lua 脚本通用 API”）。`env.lua` 专属/重点函数：

- `envconfig(table)`
  - 在**系统环境变量**基础上叠加（类似“继承系统环境 + 覆盖/新增若干变量”）
- `areaconfig(table)`
  - 使用脚本提供的变量作为基础环境（不继承系统环境）
  - 同一个 `env.lua` 里如果多次调用，按最后一次调用结果生效
- `main(path)`
  - 设置 `cherry run` 要执行的主程序路径（相对于 `software/`）
- `software()`
  - 返回当前包 `software/` 的绝对路径字符串
- `runshell(command[, cwd])`
  - 执行一条 shell 命令（字符串或一层数组）
  - 默认工作目录是 `software/`
  - `cwd` 只能是**基于 `software/` 的相对路径**
  - 绝对路径、或 `../` 这类逃出 `software/` 的路径会被拒绝
  - 命令失败（退出码非 0）会报错，中断本次运行

示例（启动前准备）：

```lua
runshell({"cmd", "/c", "echo prepare"}, ".")
runshell({"tools\\setup.bat", "init"}) -- 在 software/ 下执行
main("main.bat")
```

### `env.lua` 和命令行参数的关系

- `--no-env/-nenv`：不应用 `env.lua` 的环境变量，但仍会读取 `main(...)`
- `--force-area/-area`：强制把环境按 `areaconfig` 语义处理
- `--force-env/-env`：强制把环境按 `envconfig` 语义处理

## `uninstall.lua` 详解（卸载阶段，可选）

如果包根目录里有 `uninstall.lua`，`cherry uninstall` 会在删除版本目录前执行它。

可用函数：

- 通用函数 `pyeval` / `packname` / `print` 也可使用（见“Lua 脚本通用 API”）
- `runshell(cwd, command)`：执行命令（注意参数顺序与 `install.lua/env.lua` 不同）

`uninstall.lua` 的 `runshell(cwd, command)` 规则：

- 必须显式传入 `cwd`（工作目录）和 `command`
- `cwd` 可以是字符串或 `pyeval(...)` 返回的路径对象
- 相对路径按**包根目录**解析（不是 `software/`）
- `cwd` 必须存在且是目录，否则卸载失败并保留包
- 命令退出码非 0 会导致卸载失败并保留包

示例：

```lua
-- 在包根目录下执行
runshell(".", {"echo", "uninstall"})

-- 在 software/ 下执行（通过 pyeval 计算路径）
runshell(pyeval("__import__('pathlib').Path(r'" .. software_like_path .. "')"), {"cmd", "/c", "cleanup.bat"})
```

（实际项目里更常见的是直接传绝对路径/包内相对路径；按你的包结构组织即可。）

## `envmanager`（在 `chconfig.lua` 中管理运行环境）

如果你不想修改包里的 `env.lua`，可以在 `~/chconfig.lua` 里用 `envmanager` 给某个包（或全局）追加/覆盖环境变量。

### 基本概念

- 作用对象：
  - `envmanager.env`：按 `envconfig` 语义应用（叠加系统环境）
  - `envmanager.area`：按 `areaconfig` 语义应用（隔离系统环境）
  - `envmanager.global`：全局基础层（对所有包生效）
- 动作：
  - `override(selector_or_env, env?)`：在原有环境上叠加/覆盖
  - `cover(selector_or_env, env?)`：丢弃原有环境后只使用给定环境
- 选择器（包级规则）：
  - `{ author = "作者", name = "包名" }`（匹配该包所有版本）
  - `{ author = "作者", name = "包名", version = "1.0.0" }`（只匹配某个版本）

### 示例：给某个包追加环境变量

```lua
local config = {
  cherry_path = pyeval("__import__('pathlib').Path.home() / 'cherry'")
}
chconfig(config)

envmanager.env.override({author="demo", name="example"}, {
  MY_FLAG = "1",
  PATH = pyeval("__import__('os').environ.get('PATH','')") .. ";C:/tools"
})
```

### 示例：强制某个包使用隔离环境

```lua
envmanager.area.cover({author="demo", name="example"}, {
  PATH = "C:/Windows/System32",
  APP_MODE = "prod"
})
```

### 示例：全局规则

```lua
envmanager.global.override({
  HTTP_PROXY = "http://127.0.0.1:7890"
})
```

说明：

- 规则按 `chconfig.lua` 中的调用顺序依次生效
- `global.cover(...)` 会丢弃系统环境基础层，只保留你给的全局变量
- 包规则与全局规则会一起参与最终环境计算；`area` 模式会忽略系统层（包括 global 基础层）

## store / cache 目录结构

默认根目录：`~/cherry`

```text
~/cherry/
├── store/
│   └── <author>/
│       └── <name>/
│           └── <version>/
│               ├── manifest.json
│               ├── install.lua
│               ├── env.lua          # 如果包里有
│               ├── uninstall.lua    # 如果包里有
│               ├── readme.txt       # 如果包里有
│               └── software/        # 实际运行文件
└── cache/
    └── <sha256>@<timestamp>/        # 安装时解包目录（可被 clean 清理）
```

## 常见问题（FAQ）

### 1. 为什么 `run` 报“没有在 env.lua 里设置主程序”？

- 包里没有 `env.lua`，或者 `env.lua` 没调用 `main("...")`
- 可以改用 `exec` 指定程序路径，或补上 `env.lua`

### 2. 为什么提示“有多个匹配”？

同名包存在多个作者，或同条件匹配到多个版本/来源。请写得更具体：

- `author@name`
- `author@name:version`

### 3. `install.lua` 里 `install()` 一定要调用吗？

是。没调用 `install()` 会被视为安装未完成并报错。

### 4. `env.lua` 和 `install.lua` 的 `runshell` 一样吗？

不完全一样：

- `install.lua`：`runshell(command)`，在包内 `cache/` 执行
- `env.lua`：`runshell(command[, cwd])`，默认在 `software/` 执行，且 `cwd` 只能是 `software/` 下相对路径
- `uninstall.lua`：`runshell(cwd, command)`，必须传 `cwd`，相对路径按包根目录解析

### 5. `clean` 会删掉已安装的软件吗？

不会。`clean` 只清理 `cache/` 下的缓存目录，不动 `store/`。

## 开发与测试

```powershell
python -m unittest discover -s test
```

如果使用虚拟环境，请先安装依赖（尤其是 `lupa`）。

## 相关源码

- CLI：`cherry/cli.py`
- 配置加载：`cherry/config.py`
- 安装流程：`cherry/installer.py`、`cherry/install_tools.py`
- 运行环境：`cherry/env.py`、`cherry/envmanager.py`、`cherry/execute.py`
- store/包名解析：`cherry/store.py`、`cherry/refs.py`
- 卸载脚本：`cherry/uninstaller.py`
- 版本号：`cherry/_version.py`
