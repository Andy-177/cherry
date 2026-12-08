local system = pyeval("get_system_info()")
if system ~= "win_amd64" then
    print("Only supports win_amd64")
else
    packer("win_amd64")
    install()
end