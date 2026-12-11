-- 纯示例：卸载时在用户主目录执行一条命令。
-- 真实软件包可以在这里清理安装期间写到外面的文件。
runshell(pyeval("__import__('pathlib').Path.home()"), {"echo", "bye"})
