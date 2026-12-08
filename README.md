# cherry

cherry 是 [devkit](./devkit) 的超集：它保留 devkit 的全部能力，并在其上提供
软件包安装、环境隔离与软件库管理。

## 快速开始

```powershell
# 安装
python -m pip install -r requirements.txt

# 裸脚本方式运行
python cherry/cli.py --version
python cherry/cli.py install example.zip
python cherry/cli.py run example

# 或安装 chpymodule 后使用 cherry 命令
python -m pip install ./chpymodule
cherry --version
```

## 命令

| 命令 | 说明 |
| --- | --- |
| `cherry install <包.zip\|包.chy>` | 安装软件包（`-y` / `-n` 非交互确认） |
| `cherry uninstall <包名>` | 卸载软件包（`-y` / `-n` 非交互确认） |
| `cherry run <包名> [参数...]` | 运行 `env.lua` 里声明的主程序 |
| `cherry shell <包名> <命令>` / `cherry sh` | 在软件包环境中执行 shell 命令 |
| `cherry exec <包名> <程序> [参数...]` | 执行 `software/` 下的指定程序 |
| `cherry list [search <关键词>]` | 列出或搜索已安装软件包 |
| `cherry info <包名> [--readme\|--license]` | 查看已安装软件包信息 |
| `cherry cat <包.zip\|包.chy> [--readme\|--license]` | 查看未安装软件包信息 |
| `cherry devkit <devkit 参数...>` | 直接调用内置 devkit |
| `cherry devbox <devkit 命令> <包>` | 解包并执行包里的 devkit 配方 |

包名支持 `name`、`name:version`、`author@name`、`author@name:version`；省略版本
时选择 `vcode` / 版本号最新的一个。`@author` 形式只用于 `list search`。

`run` / `shell` / `exec` 支持 `--no-env` / `-nenv`：忽略 `env.lua` 中
`envconfig` 返回的环境变量，但仍会解析 `main`。

## 软件包结构

压缩包是平铺的，或者包含一个顶层目录：

```
example.zip
├── env.lua
├── install.lua
├── License.txt
├── manifest.json
├── readme.txt
└── softwares/
    └── win_amd64/
        └── ...
```

`manifest.json` 必填 `name`、`author`、`version`，可选 `desc`、`readme`、
`license`、`recipe`、`vcode`。同一个 `author@name` 下 `version` 或 `vcode`
重复会被拒绝安装。

- `recipe` 指定 devkit 配方，安装时先执行 `cherry devkit build <recipe>`。
- `install.lua` 必须存在，使用 `packer(system)` 把 `softwares/<system>/`
  的内容放进 `software/`，再调用 `install()` 写入 store。
- `env.lua` 可选，使用 `envconfig(table)` 配置环境变量，`main(path)` 指定
  主程序（相对 `software/`）。

安装后的布局：

```
<cherry_path>/
├── cache/<sha256>@<时间戳>/
└── store/<author>/<name>/<version>/
    ├── software/
    ├── env.lua
    ├── install.lua
    ├── manifest.json
    └── ...
```

## 配置

首次运行会在用户 HOME 下创建 `chconfig.lua`：

```lua
local config = {
    cherry_path = pyeval("__import__('pathlib').Path.home() / 'cherry'")
}
chconfig(config)
```

默认 `cherry_path` 是 `~/cherry`。测试时可用环境变量 `CHERRY_PATH` 直接指定
根目录，或用 `CHERRY_CONFIG` 指定配置文件位置。

## 开发

```powershell
# 把 devkit 源码同步进 cherry 包
python sync_devkit.py

# 构建 Python 模块版（源码同步到 chpymodule/src/cherry）
python chpymodule/sync.py

# 运行测试
python -m unittest discover -s test
```
