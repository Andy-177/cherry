# cherry

cherry 是 [devkit](./devkit) 的超集：它保留 devkit 的全部能力，并在其上提供软件包
安装、环境隔离与软件库管理。软件包用 `manifest.json` 描述，用 `install.lua` 打包、
用 `env.lua` 配置运行环境，安装结果统一落在 `cherry_path` 下的软件库（store）里。

cherry 本体是纯 Python 脚本，不安装也能直接运行；想用 `cherry` 命令或
`import cherry` 时，可以安装仓库里的 `chpymodule/`。

## 运行要求

* Python 3.10+（已在 3.13 验证）
* `lupa` — 执行 `install.lua` / `env.lua` / `chconfig.lua` 必需
* `dulwich`、`littledl`、`prompt_toolkit` — 内置 devkit 在克隆、下载、交互场景下使用
* `loguru` — 可选，缺省会自动降级为内置日志

`requirements.txt` 已锁定上述运行依赖：

```text
dulwich==1.2.17
littledl==1.0.0
prompt_toolkit==3.0.53
lupa==2.8
```

## 安装

### 裸脚本方式（无需安装）

```powershell
python -m pip install -r requirements.txt
python cherry/cli.py --version
python cherry/cli.py install example.zip
python cherry/cli.py run example
```

也可以用模块方式启动同一套源码：

```powershell
python -m cherry --version
python -m cherry install example.zip
```

### 安装为 Python 模块（可选）

`chpymodule/` 是一个空壳工程，构建时把仓库根的 `cherry/` 整个包（含内置
`devkit/`）同步进 `src/cherry/`，产出一个可 `pip install` 的 `cherry`：

```text
python chpymodule/sync.py            # 手动同步（构建时也会自动执行）
python -m pip install ./chpymodule   # 安装后得到 cherry 命令
cherry --version
python -m cherry --version
```

模块版依赖 `loguru`、`dulwich`、`littledl`、`prompt_toolkit`、`lupa`，由 pip 自动
安装；包入口内置 loguru 垫片，缺 loguru 也能运行。

### 构建独立可执行文件（可选）

PyInstaller 只用于打包，不写进 `requirements.txt`，单独装进 venv：

```text
python -m venv venv
venv\Scripts\pip.exe install -r requirements.txt
venv\Scripts\pip.exe install pyinstaller
```

在仓库根目录执行（Windows，产物在 `dist\cherry\`）：

```text
venv\Scripts\pyinstaller.exe -D -c -n cherry -y --clean -p . -p cherry --collect-submodules devkit --exclude-module cherry.devkit --collect-binaries lupa --hidden-import lupa.lua54 --copy-metadata littledl --collect-binaries dulwich --hidden-import win32_setctime --hidden-import colorama --hidden-import colorama.win32 --hidden-import colorama.winterm --hidden-import h2 --hidden-import httpcore._async.http2 --hidden-import httpcore._sync.http2 --hidden-import anyio._backends._asyncio --exclude-module dulwich.tests --exclude-module tkinter --distpath dist --workpath build\pyinstaller --specpath build\pyinstaller cherry\__main__.py
```

打包后直接使用：

```text
dist\cherry\cherry.exe --version
dist\cherry\cherry.exe install example.zip
dist\cherry\cherry.exe run example
```

`-D` 产出多文件目录（启动快，推荐）；把 `-D` 换成 `-F` 会得到单文件
`dist\cherry.exe`，首次启动需要先解压到临时目录，速度会慢一些。

关键参数：

* `-p . -p cherry`：让分析器找到 `cherry` 包和内置的 `devkit`（位于
  `cherry/devkit/`）；
* `--collect-submodules devkit --exclude-module cherry.devkit`：把内置 devkit 以
  顶层 `devkit` 收集，并排除重复的 `cherry.devkit` 别名，避免同一份源码被收集两次
  而丢失子模块；
* `--collect-binaries lupa --hidden-import lupa.lua54`：lupa 在运行时按包目录内容
  动态选择 Lua 扩展，PyInstaller 静态分析发现不了，必须手动收集；
* `--copy-metadata littledl`、`--collect-binaries dulwich` 及后面的
  `--hidden-import`：内置 devkit 的下载、克隆与 HTTP 能力所需；
* `--exclude-module dulwich.tests --exclude-module tkinter`：排除用不到的模块，
  减小体积。

入口用 `cherry\__main__.py`（只做 `from cherry.cli import main`）；不要把带相对
导入的 `cherry\cli.py` 直接当顶层脚本入口。

## 命令

```text
cherry install <包.zip|包.chy>            # 安装软件包
cherry uninstall <包名>                   # 卸载软件包
cherry clean                              # 删除 cache 中所有缓存软件包
cherry run <包名> [参数...]               # 运行 env.lua 声明的主程序
cherry shell <包名> <命令...>             # 在软件包环境中执行 shell 命令
cherry sh <包名> <命令...>                # shell 的别名
cherry exec <包名> <程序> [参数...]       # 执行 software/ 下的指定程序
cherry list                              # 列出已安装软件包
cherry list search <关键词>               # 搜索已安装软件包
cherry list <关键词>                      # 同上（省略 search 也可）
cherry info <包名> [--readme|--license]   # 查看已安装软件包信息
cherry cat <包.zip|包.chy> [--readme|--license]  # 查看未安装软件包信息
cherry devkit <devkit 参数...>            # 直接调用内置 devkit
cherry devbox <命令> <包.zip|包.chy> [--recipe 配方.json]  # 解包并执行 devkit 配方
cherry --version
```

| 命令 | 说明 |
| --- | --- |
| `install` | 安装 `.zip` / `.chy` 软件包；`-y` / `-n` 非交互确认 |
| `uninstall` | 卸载软件包；`-y` / `-n` 非交互确认 |
| `clean` | 删除 `cache/` 下的所有缓存软件包文件夹 |
| `run` | 运行 `env.lua` 里 `main()` 声明的主程序 |
| `shell` / `sh` | 切到软件包的 `software/` 目录并执行一条 shell 命令 |
| `exec` | 执行 `software/` 下指定的程序 |
| `list` | 列出或搜索已安装软件包；`-ninfo` / `--no-info` 不显示 `desc` |
| `info` | 查看已安装包；`--readme` 只看 readme，`--license` 只看许可证 |
| `cat` | 查看未安装包，参数与 `info` 相同 |
| `devkit` | 参数原样透传给 cherry 内置的 devkit |
| `devbox` | 解包软件包，并用内置 devkit 执行根目录配方；默认 `recipe.json` |

### 包名规则

所有涉及“包名”的命令都接受下列形式；未写版本时选择最新版本。

| 形式 | 含义 |
| --- | --- |
| `name` | 软件名；若多个作者用了同名软件会报歧义 |
| `name:version` | 指定软件名与版本号 |
| `author@name` | 指定作者与软件名，匹配其所有版本 |
| `author@name:version` | 完整包名，精确到版本 |
| `@author` | 该作者的所有软件包，**只用于搜索** |

“最新”完全由 `vcode` 判定：`vcode` 更大者更新，与 `version` 字符串无关。
`version` 只负责展示、拼包名和决定 store 里的目录名。`run` / `exec` / `shell`
取单个 `vcode` 最大的包；`uninstall` 会删除匹配到的全部版本。

```powershell
cherry run example                     # 最新版本
cherry run examplea@example:1.0.0      # 精确版本
cherry list search @examplea           # 搜索作者
```

### 交互确认与环境参数

* `install` / `uninstall` 默认逐项询问 `y/n`；`-y` / `--yes` 自动确认，
  `-n` / `--no` 自动取消。
* `run` / `exec` / `shell` 支持 `--no-env` / `-nenv`：忽略 `env.lua` 里
  `envconfig` / `areaconfig` 返回的环境变量，但仍然解析 `main`；`chconfig.lua`
  里 `envmanager` 的规则不受影响。这些 cherry 选项必须写在软件包前面，软件包
  后面的同名参数会原样传给主程序或 shell 命令。
* 同样支持 `--force-area` / `-area`：无视 `env.lua` 用的是哪种配置函数，强制按
  `areaconfig` 的隔离模式执行；`--force-env` / `-env` 则强制按 `envconfig` 的
  叠加模式执行。两者不能同时使用。

## 快速开始

```powershell
python cherry/cli.py install example.zip
python cherry/cli.py run example
python cherry/cli.py list
python cherry/cli.py info example
python cherry/cli.py uninstall example
python cherry/cli.py clean
```

`chexample/example/` 是一个可直接打包的最小示例包；`chexample/store/` 是它安装后的
目录样例。

## 软件包

### 文件格式

cherry 支持两种后缀，内容完全相同：

* `.zip` — 普通 zip 压缩包；
* `.chy` — 在 zip 前面加 3 字节魔数 `63 68 79`（ASCII `chy`）。

读取 `.chy` 时会检查并剥离 `chy` 魔数；后缀是 `.chy` 但缺少魔数会报错，带魔数的
文件则一律按 `.chy` 处理。zip 解压带 zip-slip 防护，越界路径会被拒绝。

### 目录结构

压缩包可以是**平铺**的，也可以包含**一个**顶层目录。包根目录里必须有
`manifest.json`：

```text
example.zip
├── env.lua
├── install.lua
├── License.txt
├── manifest.json
├── readme.txt
├── uninstall.lua          # 可选，卸载前执行
└── softwares/
    └── win_amd64/
        ├── hi.txt
        └── ...
```

也可以打成单顶层目录：

```text
example.zip
└── example/
    ├── env.lua
    ├── install.lua
    ├── manifest.json
    ├── uninstall.lua      # 可选
    └── ...
```

平铺和单顶层目录都支持；如果出现多个 `manifest.json` 且无法确定包根目录，会拒绝
安装。包内可以直接自带 `software/`：如果你的包只针对一个系统，把文件放进
`software/` 后在 `install.lua` 里只调用 `install()` 即可，不需要 `packer()`。

安装进 store 时，只有包根目录下的**文件**和 `software/` 目录会被复制；`softwares/`
等其它子目录一律不会进入 store。

### manifest.json

`manifest.json` 是软件包的元数据，必填 `name`、`author`、`version`、`vcode`，
其余字段可选：

```json
{
    "name": "example",
    "author": "examplea",
    "version": "1.0.0",
    "vcode": 0,
    "desc": "This is an example",
    "readme": "readme.txt",
    "license": "License.txt"
}
```

| 字段 | 必填 | 类型 | 说明 |
| --- | --- | --- | --- |
| `name` | 是 | string | 软件名，安装到 `store/<author>/<name>/` |
| `author` | 是 | string | 作者名，安装到 `store/<author>/` |
| `version` | 是 | string | 版本号，仅用于展示和安装到 `store/<author>/<name>/<version>/` |
| `vcode` | 是 | int | 数字版本号，越大越新，是判断新旧的唯一依据 |
| `desc` | 否 | string | 一句话描述，默认空字符串 |
| `readme` | 否 | string / null | readme 文件名，必须与 `manifest.json` 同目录 |
| `license` | 否 | string / null | 许可证文件名，必须与 `manifest.json` 同目录 |

校验规则：

* `name` / `author` / `version` 必须是非空字符串，且不能包含路径分隔符 `/`、`\`，
  也不能包含 `:`、`@`、NUL，或等于 `.` / `..`；
* `desc` 必须是字符串（`null` 视为空字符串）；
* `readme` / `license` 必须是字符串或 `null`，空字符串视为 `null`；
  这些字段只接受与 `manifest.json` 同目录的文件名，不会把 `/`、`\` 当路径解析；
* `vcode` 必须提供且是整数（布尔值不算）。

例如包根目录下有 `script/readme.txt`，把 `readme` 写成 `script/readme.txt` 不会
读取子目录里的文件，而是把整个 `script/readme.txt` 当作一个文件名查找。

同一个 `author@name` 下：

* `version` 重复会拒绝安装；
* `vcode` 重复同样会拒绝安装；
* `author` 或 `name` 不同就算不同的软件包，各自的 `version` / `vcode` 互不影响。

安装成功后，store 里的 `manifest.json` 是原样复制的，不会额外写入 `packer`、
`env` 之类的字段。

### 公共 Lua 辅助

所有包脚本（`install.lua` / `env.lua` / `uninstall.lua`）和 `chconfig.lua` 都能使用：

| 函数 | 说明 |
| --- | --- |
| `pyeval(expr)` | 求值 Python 表达式 |
| `packname(text)` | 把 `作者名@软件名[:版本号]` 解析成 `{name=..., author=..., version=...}` 表 |

`packname` 至少要求写成 `作者名@软件名`；`packname("tool")`、`packname("@author")`
这类缺少作者或软件名的形式会报错。没有版本号时，返回的表里不含 `version` 字段：

```lua
local a = packname("example@tool")
-- {name = "tool", author = "example"}

local b = packname("example@tool:v6.7")
-- {name = "tool", author = "example", version = "v6.7"}
```

它可以直接配合 `envmanager` 使用：

```lua
envmanager.env.override(packname("examplea@example"), {FOO = "1"})
```

### install.lua

每个包**必须**有 `install.lua`，且文件名不能改。它是标准 Lua 脚本，由 cherry 注入
九个专属能力：

| 函数 | 说明 |
| --- | --- |
| `pyeval(expr)` | 求值一个 Python 表达式并返回结果 |
| `dl(url)` | 下载文件到包内 `cache/` |
| `unzip(file)` | 解压 `cache/` 下的 zip，自动决定解压目录 |
| `push(folder)` | 把 `cache/<folder>/` 复制到 `softwares/<folder>/` |
| `copy(source, target)` | 把 `cache/` 下的文件或文件夹复制到 `softwares/<target>/` |
| `runshell(command)` | 在 `cache/` 里执行一条 shell 命令，并打印工作目录和命令 |
| `dkrun(recipe)` | 用内置 devkit 执行包根目录下的配方文件 |
| `packer(candidate)` | 清空 `software/` 后把 `softwares/<候选包名>/` 的内容复制进去 |
| `install()` | 把当前包根目录安装进 store，只能调用一次 |

`pyeval` 的命名空间包含完整 Python `builtins`，以及 `get_system_info()`（返回当前
系统标识，如 `win_amd64`）。`dkrun` 接收一个配方文件名（与 `manifest.json` 同目录），
内部执行 `cherry devkit build <配方>`；配方不存在或退出码非 0 都会让安装失败。
`packer` 的参数是**候选包名**，也就是 `softwares/` 下第一层文件夹的名字，用来在
多个候选包之间选择要安装的那一份；它不一定是系统标识，只是恰好可以按系统命名。
`packer` 与 `install` 互不依赖：`packer` 只负责用 `softwares/<候选包名>/` 重新
生成 `software/`，执行时会先删除 `software/` 里已有的全部内容；
`softwares/<候选包名>/` 不存在会报错。`install()` 只负责把包根目录和 `software/`
安装进 store，要求 `software/` 已存在；单系统包可以直接在包里放 `software/`，只
调用 `install()`。

`dl` / `unzip` / `push` / `runshell` 是 devkit 配方能力的简化版，由 cherry 自己
实现，**不依赖 devkit**。它们只接受最简单的参数：`dl` 不能指定系统，`unzip`
不能指定 `system` / `extract`，`runshell` 只能执行单条命令。需要完整配方能力时请
使用 `dkrun()`。

`copy` **不是** devkit 配方能力，而是 cherry 为安装脚本额外提供的文件复制助手，
不对应任何 devkit 配方字段。

* `dl(url)` 把文件下载到包根目录的 `cache/`，文件名从链接推导；目录不存在会自动
  创建。下载时显示进度条，并打印 `正在下载<文件名>`。
* `unzip(file)` 只解压 `cache/` 里的 zip，并自动选择目标目录：
  - 压缩包内部是平铺的（类似 cherry 包）时，解压到与压缩包同名的文件夹，例如
    `tool.zip` -> `cache/tool/`；
  - 第一层只有一个文件夹、且同级没有其它文件或文件夹时，直接把该文件夹提取到
    cache 下，例如 `tool-main/...` -> `cache/tool-main/...`；
  - 其它情况同样解压到与压缩包同名的文件夹。
  解压时显示进度条，并打印 `正在解压<文件名>`；返回解压后的目录路径。
* `push(folder)` 把 `cache/` 下的文件夹连同内容复制到 `softwares/<folder>/`，
  之后可以交给 `packer()`。`folder` 可以是文件夹名，也可以是 `unzip()` 返回的
  路径。示例：`push(unzip("tool.zip"))`。
* `copy(source, target)` 把 `cache/` 下的文件或文件夹复制到 `softwares/<target>/`
  里，并保留源文件/文件夹名。`source` 是以包内 `cache/` 为根的路径，`target` 是
  `softwares/` 下的相对目录。例如
  `copy("bin/example.exe", "win_amd64/bin")` 会把 `cache/bin/example.exe` 复制到
  `softwares/win_amd64/bin/example.exe`。目标目录不存在会自动创建，同名目标会先
  删除。
* `runshell(command)` 在 `cache/` 里执行一条 shell 命令，例如
  `runshell({"echo", "hello"})`；执行前始终打印实际使用的工作目录和命令，
  命令退出码非 0 会让安装失败。

示例：

```lua
dl("https://example.com/win_amd64.zip")
push(unzip("win_amd64.zip"))

local system = pyeval("get_system_info()")
if system ~= "win_amd64" then
    print("Only supports win_amd64")
else
    packer("win_amd64")
    install()
end
```

上面例子里的 `win_amd64` 只是 `softwares/` 下的候选包文件夹名，不是 `packer`
的固定系统参数；候选包也可以按其它情况命名。

单系统包如果已经把文件放在包里的 `software/`，安装脚本可以只有：

```lua
install()
```

如果需要完整配方，也可以继续使用：

```lua
dkrun("recipe.json")
packer("win_amd64")
install()
```

`install()` 和 `packer()` 是两件独立的事：包里自带的 `software/` 会被 `install()`
直接安装；如果调用了 `packer()`，它会先清空 `software/`，再复制指定候选包目录。

`install()` 落库时只复制包根目录下的文件和 `software/` 目录；`cache/`、
`softwares/`、`.devkit`、`.dkcache`、`__pycache__`、`.git` 以及任何其它子目录都
不会被复制进 store。

### env.lua

`env.lua` 可选，文件名不能改，用于描述软件包的运行环境。它由 cherry 注入五个专属
能力：

| 函数 | 说明 |
| --- | --- |
| `pyeval(expr)` | 同 `install.lua`，求值 Python 表达式 |
| `software()` | 返回当前包 `software/` 目录的绝对路径 |
| `envconfig(table)` | 交出环境变量表，叠加到系统环境上，键值会被转换成字符串 |
| `areaconfig(table)` | 用法同 `envconfig`，但完全替换系统环境，避免变量污染 |
| `main(path)` | 声明主程序路径，**相对 `software/`** |

```lua
local env = {
    aaa = software()
}
envconfig(env)
main("bin/main.exe")
```

* `envconfig` / `areaconfig` 的值会转成字符串：`nil` → `""`，
  `true` / `false` → `"1"` / `"0"`，其余用 `str()`；
* 调用过 `envconfig` 后，`run` / `exec` / `shell` 启动的子进程环境会在系统环境上
  **叠加**这张表；
* 调用过 `areaconfig` 后，子进程环境会被这张表 **完全替换**，不再继承任何系统
  环境变量，适合需要完全隔离、避免变量污染的软件包；
* 同一 `env.lua` 里同时调用两者时，以最后一次调用的模式为准；
* `chconfig.lua` 里的 `envmanager` 可以在不修改 `env.lua` 的前提下追加或替换这些
  环境变量，详见“配置：chconfig.lua”；
* 命令行 `--force-area` / `-area` 会强制所有环境配置按 `areaconfig` 处理；
  `--force-env` / `-env` 会强制所有环境配置按 `envconfig` 处理；两者不能同时
  使用，`--no-env` 的优先级最高；
* 两者都没调用时子进程继承系统环境；
* `main` 指定的是相对 `software/` 的路径，`run` 会据此执行主程序；
* `--no-env` / `-nenv` 只丢弃 `envconfig` / `areaconfig` 的结果，仍然会解析 `main`；
  `chconfig` 的 `envmanager` 仍然生效。

### uninstall.lua

`uninstall.lua` 可选，文件名不能改，放在包根目录；安装后会随其它根文件一起进入
store。执行 `cherry uninstall` 时，cherry 会在删除版本目录**之前**运行它；脚本
失败会保留软件包。

卸载脚本只注入两个函数：

| 函数 | 说明 |
| --- | --- |
| `pyeval(expr)` | 同 `install.lua`，求值 Python 表达式 |
| `runshell(cwd, command)` | 在 `cwd` 里执行一条 shell 命令 |

`runshell` 和安装脚本里的不同：卸载脚本必须显式传入工作目录（`pyeval` 返回的
`Path` 或字符串都可以），因为安装期的包内 `cache/` 此时已经不存在。相对路径按
包根目录解析；执行前会始终打印实际使用的工作目录和命令。`cwd` 不存在或命令退出码
非 0 都会让卸载失败，版本目录不会被删除。

```lua
runshell(pyeval("__import__('pathlib').Path.home()"), {"echo", "hello"})
```

上面的例子会在用户主目录执行 `echo hello`。

`install.lua` / `env.lua` / `uninstall.lua` 共有的函数只有 `pyeval`：
`dl` / `unzip` / `push` / `copy` / `dkrun` / `packer` / `install` 只存在于安装阶段，
`software` / `envconfig` / `areaconfig` / `main` 只存在于运行阶段。`runshell`
在安装和卸载阶段都存在，但签名不同：安装脚本是 `runshell(command)`，工作目录固定为包内 `cache/`；
卸载脚本是 `runshell(cwd, command)`，必须自己指定工作目录。

## 安装流程

`cherry install <包>` 的完整过程：

1. 读取并校验压缩包与 `manifest.json`，计算原始字节的 `sha256`；
2. 打印 `desc`、`----------`、readme，询问“是否继续安装(y/n)”；
3. 打印许可证（没有则打印 `No License`），询问“是否同意许可(y/n)”；
4. 解压到 `<cherry_path>/cache/<sha256>@<时间戳>`；
5. 执行 `install.lua`；脚本可用 `dl()` / `unzip()` / `push()` / `copy()` 处理包内
   `cache/`，用 `dkrun()` 执行配方，由 `packer()` 生成 `software/`，由 `install()`
   落库；单系统包也可以直接使用包里自带的 `software/`；
6. 把包根目录下的文件和 `software/` 目录复制进 store（`manifest.json` 原样保留），
   然后原子改名到最终目录。

安装输出示例：

```text
This is an example
----------
This is an example!!!

是否继续安装(y/n)
y

No License

是否同意许可(y/n)
y

执行install.lua
正在执行recipe.json
recipe 的日志输出

配方执行完毕

设置软件结构中

软件安装成功
```

取消安装会输出 `已取消安装`；卸载取消会输出 `已取消卸载`。

### 缓存（cache）

每次安装都会在缓存目录新建一个条目：

```text
<cherry_path>/cache/<sha256>@<时间戳>/
```

`sha256` 是压缩包原始字节（含 `.chy` 魔数）的摘要，时间戳用于区分同一包的多次
安装。解压、配方构建、`install.lua` 都在这个目录里进行。

`cherry clean` 会删除缓存根目录下的所有文件夹，也就是这些缓存软件包；直接放在
`cache/` 根目录下的文件不会被删除。删除失败时会继续清理其它文件夹，并报告失败项。

```powershell
cherry clean
# 已清理2个缓存软件包
```

`install.lua` 里的 `dl()` 和 `unzip()` 使用的是**包根目录下**的 `cache/`（例如
`<cherry_path>/cache/<sha256>@<时间戳>/cache/`），不会写进上面的全局缓存根目录。
这个 `cache/` 是安装期的临时目录，不会进入 store。

### 软件库（store）

安装完成的软件包按 `作者/软件名/版本号` 存放：

```text
<cherry_path>/
├── cache/
└── store/
    └── <author>/
        └── <name>/
            └── <version>/
                ├── software/          # packer() 生成的实际程序
                ├── env.lua
                ├── install.lua
                ├── License.txt
                ├── manifest.json
                ├── readme.txt
                └── uninstall.lua      # 可选
```

store 里只保留包根目录下的文件和 `software/`；`manifest.json` 原样复制，不会
补写 `packer` / `env` 字段，`softwares/` 等构建期目录也不会保留。卸载时会先执行
`uninstall.lua`（如果有），再删除对应版本目录，并顺手清理变空的作者/软件名目录。

## 使用已安装的软件包

### run

运行 `env.lua` 里 `main()` 声明的主程序，并把后面的参数原样传给它：

```powershell
cherry run example
cherry run example --help          # --help 传给软件包主程序
cherry run examplea@example:1.0.0 arg1 arg2
```

当前工作目录是软件包的 `software/`。若 `env.lua` 调用了 `envconfig`，子进程环境会
在系统环境上叠加该表；若调用了 `areaconfig`，则只使用该表、完全忽略系统环境；
都没调用时继承系统环境。若软件包没有 `env.lua`，或 `env.lua` 没有调用
`main()`，`run` 会报错并提示没有设置主程序。

### exec

执行 `software/` 下指定的程序。程序路径可以是相对 `software/` 的路径，也可以是绝对
路径：

```powershell
cherry exec example bin/tool.exe --version
cherry exec example tool.bat x y
```

行为与 `run` 相同：cwd 为 `software/`，环境按 `env.lua` 处理，参数原样透传。

### shell / sh

把命令用空格拼接成一条 shell 字符串，在 `software/` 目录下执行：

```powershell
cherry shell example dir
cherry shell example echo hello
cherry sh example where python
```

由于走系统 shell，管道、重定向、`&&` 都可以使用。

### 退出码

| 码 | 含义 |
| --- | --- |
| `0` | 成功 |
| `1` | cherry 自身报错（参数、manifest、安装、查询等） |
| 子进程退出码 | `run` / `exec` / `shell` 透传被启动程序的退出码 |
| `130` | Ctrl+C 中断 |

## 配置：chconfig.lua

首次运行会在用户 HOME 下创建配置文件 `~/chconfig.lua`：

```lua
local config = {
    cherry_path = pyeval("__import__('pathlib').Path.home() / 'cherry'")
}
chconfig(config)
```

`chconfig` 是配置脚本的专属函数，用来交出配置表；`pyeval` 用于求值 Python 表达式。
`cherry_path` 是 cherry 的根目录，store 和 cache 都在它下面，默认是 `~/cherry`。

可以改成任意路径：

```lua
local config = {
    cherry_path = pyeval("__import__('pathlib').Path('D:/Cherry')")
}
chconfig(config)
```

相对路径会相对于配置文件所在目录解析。配置脚本与 `env.lua` / `install.lua` 互不
通用：配置脚本额外拥有 `chconfig` 和 `envmanager`，包脚本则各自拥有自己的专属
函数，公共能力是 `pyeval` 和 `packname`。

### 运行环境管理：envmanager

`envmanager` 用来在不修改软件包的前提下管理 `run` / `exec` / `shell` 的环境。
它只影响 cherry 启动的子进程，不会修改系统环境，也不会改写任何 `env.lua`；规则
按脚本里的调用顺序依次生效。

```lua
local config = {
    cherry_path = pyeval("__import__('pathlib').Path.home() / 'cherry'")
}

-- 给 examplea@example 的所有版本叠加变量
envmanager.env.override(packname("examplea@example"), {
    FOO = "1",
})

-- 只对 1.0.0 生效：忽略它自己的 envconfig，改用这里的环境
envmanager.env.cover(packname("examplea@example:1.0.0"), {
    ONLY = "1",
})

-- area 版本对应 areaconfig 的隔离模式
envmanager.area.override(packname("examplea@tool"), {TOOL = "1"})
envmanager.area.cover(packname("examplea@tool"), {ONLY_TOOL = "1"})

-- 所有包共享的基础环境层
envmanager.global.override({GLOBAL = "1"})  -- 系统环境 + GLOBAL
envmanager.global.cover({GLOBAL = "1"})     -- 只用 GLOBAL，忽略系统环境

chconfig(config)
```

| 调用 | 最终环境 |
| --- | --- |
| `envmanager.env.override(selector, env)` | 系统环境 + 包自身环境 + `env` |
| `envmanager.env.cover(selector, env)` | 系统环境 + `env`（忽略包自身环境） |
| `envmanager.area.override(selector, env)` | 包自身环境 + `env`（忽略系统环境） |
| `envmanager.area.cover(selector, env)` | 只有 `env`（忽略包自身环境和系统环境） |
| `envmanager.global.override(env)` | 把 `env` 叠加到系统环境，作为所有包的“系统层” |
| `envmanager.global.cover(env)` | 用 `env` 取代系统环境，作为所有包的“系统层” |

* `selector` 必须有非空的 `name` 和 `author`；`version` 可选，省略时匹配该作者下
  该软件名的所有版本；
* `env.*` / `area.*` 相当于在 `env.lua` 末尾追加一次 `envconfig` / `areaconfig`，
  规则本身决定最终是叠加系统环境还是隔离系统环境；
* 多条规则命中同一个包时按调用顺序依次应用，后面的 `cover` / `override` 会继续
  作用于前一条的结果；
* `env` 的值转换规则与 `envconfig` 一致：`nil` → `""`，`true` / `false` →
  `"1"` / `"0"`，其余用 `str()`；
* `global` 只改变“系统层”：包自己的 `envconfig` 仍会叠加在它上面；`areaconfig`
  仍然忽略系统层，因此也不会使用 `global` 设置的环境；
* `--force-area` / `--force-env` 只影响 `env.lua` 里的环境函数，`envmanager` 的
  `env` / `area` 规则仍按自身规则生效；
* `--no-env` / `-nenv` 只忽略 `env.lua` 的环境，`envmanager` 仍然生效。

### 环境变量覆盖

测试或脚本可以直接用环境变量接管，不读取也不创建 `chconfig.lua`：

| 变量 | 作用 |
| --- | --- |
| `CHERRY_PATH` | 直接指定 cherry 根目录 |
| `CHERRY_CONFIG` | 指定 `chconfig.lua` 的位置 |

```powershell
$env:CHERRY_PATH = "D:\CherryTest"
$env:CHERRY_CONFIG = "D:\CherryTest\chconfig.lua"
```

## 查询与输出

### list / list search

列出全部已安装软件包；`search` 后面跟关键词，或直接跟关键词也可以。匹配范围是
软件名、作者名、`author@name`、`author@name:version`，`@author` 只匹配作者：

```powershell
cherry list
cherry list search example
cherry list search @examplea
cherry list example
cherry list -ninfo                 # 不显示 desc
```

输出示例：

```text
example
author: examplea
version: 1.0.0
This is an example

xxxxx
author: xxxxxx
version: 1.0.0
xxxxxxxxxxxxxxxx
```

### info / cat

`info` 查看已安装软件包，`cat` 查看未安装的 `.zip` / `.chy`，两者参数一致：

```powershell
cherry info example
cherry info example --readme
cherry info example --license

cherry cat example.zip
cherry cat example.zip --readme
cherry cat example.zip --license
```

默认输出 `desc`、分隔线、readme：

```text
This is an example
----------
This is an example!!!
```

`--readme` 只输出 readme（没有则 `No Readme`），`--license` 只输出许可证（没有则
`No License`）。

### uninstall

```powershell
cherry uninstall example
cherry uninstall examplea@example
cherry uninstall example:1.0.0
cherry uninstall example -y
```

`name` / `author@name` 会删除匹配到的所有版本（`name` 在多个作者下同名时会报歧义），
`name:version` / `author@name:version` 只删指定版本。每个版本目录里如果有
`uninstall.lua`，会先执行它再删除；脚本失败时该软件包会保留。交互输出：

```text
将要卸载软件包，是否继续(y/n)
y
执行uninstall.lua
工作目录: C:\Users\example
执行命令: echo hello
卸载完成
```

## cherry devkit 与 cherry devbox

* `cherry devkit <参数...>` 把参数原样交给 cherry 内置的 devkit，等价于直接运行
  内置的那一份 devkit；
* `cherry devbox <命令> <包>` 用于**尚未安装**的软件包：它把包解压到 cache，然后
  用内置 devkit 执行包根目录下的配方。省略命令时默认 `build`，默认配方文件名是
  `recipe.json`；可以用 `--recipe <文件名>` 指定其它根目录配方。找不到配方时提示
  “该软件包没有配方”并以非 0 退出。

```powershell
cherry devkit --version
cherry devbox build example.zip
cherry devbox build example.zip --recipe custom.json
```

cherry 只负责解包、定位配方和透传参数；配方本身的内容仍由内置 devkit 解释执行。

## 目录结构

```text
cherry/
├── cherry/                  # cherry 源码（裸脚本与模块版共用）
│   ├── cli.py               # 命令行入口
│   ├── cache.py             # cherry clean 缓存清理
│   ├── config.py            # chconfig.lua 与目录布局
│   ├── devbox.py            # cherry devbox
│   ├── dkb.py               # cherry 与 devkit 的唯一胶水层
│   ├── env.py               # env.lua 执行
│   ├── execute.py           # run / exec / shell
│   ├── installer.py         # 安装流程、install.lua 专属函数
│   ├── install_tools.py     # dl / unzip / push / copy / runshell
│   ├── lua.py               # lupa 运行时与 pyeval
│   ├── manifest.py          # manifest.json 校验
│   ├── package.py           # .zip / .chy 读取与解压
│   ├── progress.py          # 下载/解压进度条
│   ├── store.py             # 包名解析、查询、卸载
│   ├── uninstaller.py       # uninstall.lua 执行
│   └── devkit/              # 内置 devkit（由 sync_devkit.py 同步生成）
├── chexample/               # 最小示例包与安装结果样例
├── chpymodule/              # Python 模块版壳工程
├── devkit/                  # devkit 本体（独立维护）
├── test/                    # 单元测试
├── requirements.txt
├── sync_devkit.py           # devkit/devkit -> cherry/devkit 同步器
└── README.md
```

## 开发

```powershell
# 把 devkit 源码同步进 cherry 包（修改 devkit 后必须执行）
python sync_devkit.py

# 把 cherry 源码同步进 chpymodule/src/cherry（构建时也会自动执行）
python chpymodule/sync.py

# 运行测试
python -m unittest discover -s test
```

`cherry/devkit/` 是已提交的同步副本；`chpymodule/src/cherry/` 与
`dkpymodule/src/devkit/` 被 `.gitignore` 忽略，由同步脚本生成。
