local env = {
    aaa = software()
}
-- envconfig 会叠加系统环境；需要完全隔离时换成 areaconfig(env)。
envconfig(env)