ppk("https://example.com/package.zip")
install("package.zip")
install("example.zip")
function win_amd64 ()
    path = runshell("echo %aaa%")
    runshell("type" .. " " .. path)
    runshell("echo hello")
end
local system = pyeval("get_system_info()")
if system ~= "win_amd64"
    print("Only supports win_amd64")
else
    win_amd64()
end