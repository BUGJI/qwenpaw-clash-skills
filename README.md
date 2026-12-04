# qwenpaw-clash-skills

> 与宿主无关：只在 QwenPaw 上开发/验证过，但脚本不依赖任何 agent SDK，
> 拷到任何支持 Agent Skills 约定的宿主（DeepSeek Harness、Claude Code、Codex 等）都能用。

**Clash / Mihomo 内核控制** skill，与宿主无关。通过 external controller REST API 操作代理内核：查版本/配置、列代理组与节点、**切换节点**、测延迟、查规则/连接/内存、切全局模式、断开连接。

纯 Python 标准库（urllib）实现，**零第三方依赖**，输出 JSON。

## 能力

- **查询**：`version` / `configs` / `proxies` / `test` / `rules` / `connections` / `memory`
- **轻写**：`switch <组> <节点>`（切换节点，关键字模糊匹配）
- **影响全局（建议加审批）**：`mode <rule|global|direct>`、`close <id|all>`

## 安装

本仓库是一个**与宿主无关**的 Agent Skill 包：`SKILL.md` 是指令，`scripts/clash.py` 是可独立运行的 CLI，
不 import 任何 agent SDK，核心逻辑只用 Python 标准库。

```bash
git clone https://github.com/BUGJI/qwenpaw-clash-skills
cp -r qwenpaw-clash-skills ~/skills/clash          # 目录名用 clash
```

只要宿主支持 Agent Skills 约定（`skills/<name>/SKILL.md`），拷进去即可被发现；
宿主若要求显式启用，在它的技能/agent 配置里打开这个 skill。
也可以完全不用 skill 机制，直接 `python3 scripts/clash.py <子命令>` 当普通命令行工具用。


## 配置

```bash
cp config.env.example config.env && chmod 600 config.env
```

编辑 `config.env`（凭据已被 .gitignore 忽略，不会提交）：

```
CLASH_URL=http://127.0.0.1:9090
CLASH_SECRET=<你的 external-controller secret>
```

`CLASH_SECRET` 是 mihomo 配置 `external-controller` 的 `secret` 字段值。认证方式：`Authorization: Bearer <secret>`，静态值无过期问题。

## 用法

```bash
python3 scripts/clash.py <子命令> [参数]

# 查看代理组与当前节点
python3 scripts/clash.py proxies "🔰 选择节点"

# 测延迟（免费节点对谷歌系超时属正常，可 --url 换目标）
python3 scripts/clash.py test "🔰 选择节点" --timeout 3000

# 切换节点
python3 scripts/clash.py switch "🔰 选择节点" "🇯🇵 免费-日本5"

# 查看规则 / 内存 / 连接
python3 scripts/clash.py rules --filter billibilli
python3 scripts/clash.py memory
```

完整命令参考见 `SKILL.md`。

## 已知坑（实测 mihomo v1.19.30）

- `/memory` 是**流式接口**（持续推送永不结束），脚本只读第一帧立即断开；不要改回普通读取。
- 部分实例 `/connections` 返回 `connections:null`（统计关闭），脚本会降级为累计流量。

## License

MIT
