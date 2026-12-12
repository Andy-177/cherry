-- 安装时如果需要在线资源，可以使用 cherry 提供的下载/解压助手：
-- dl("https://example.com/tool.zip")
-- push(unzip("tool.zip"))
-- copy("bin/example.exe", "win_amd64/bin")
-- runshell({"echo", "hello"})
-- 这些助手在包根目录的 cache/ 里工作，不会进入安装后的 store。

local system = pyeval("get_system_info()")
if system ~= "win_amd64" then
    print("Only supports win_amd64")
else
    -- packer 的参数是 softwares 下第一层文件夹名（候选包名），不一定是系统标识。
    packer("win_amd64")
    install()
end
