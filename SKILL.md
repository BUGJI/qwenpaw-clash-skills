---
description: 'Use this skill when the user wants to control Clash/Mihomo proxy core:
  check version/config, list proxy groups and nodes, switch selected node, test node
  latency, view rules, check connections/traffic/memory, or disconnect connections.
  用户需要操作 Clash/Mihomo 内核（查版本/配置、看代理组与节点、切换节点、测延迟、查规则/连接/流量/内存、断开连接）时使用。'
name: clash
---

# clash — Clash / Mihomo external controller 控制

通过 Clash/Mihomo 的 external controller REST API 操作代理内核：查版本/配置、列代理组与节点、切换节点、测延迟、查规则/连接/内存。核心脚本 `scripts/clash.py` 纯标准库实现（urllib），零依赖，凭据从 `config.env` 自动读取。

## 前提

- 凭据在 `config.env`（skill 目录下，600 权限），脚本自动读取，**不要**在命令行传密码：
  ```
  CLASH_URL=http://127.0.0.1:9090
  CLASH_SECRET=<external-controller-secret>
  ```
- 认证方式：`Authorization: Bearer <secret>`。secret 是静态值，**无过期/续期问题**（与 qBittorrent 的 SID 不同），每次调用自动读取即可。
- 用 `python3` 执行脚本。

## 执行方式

所有操作通过 `execute_shell_command` 调用：

```bash
python3 <skill_dir>/scripts/clash.py <子命令> [参数]
```

`<skill_dir>` 是当前 skill 目录的绝对路径（系统提示里可见）。

## 命令参考

### 查询（免审批）

| 命令 | 说明 | 示例 |
| --- | --- | --- |
| `version` | 内核版本（mihomo/meta 标识） | `clash.py version` |
| `configs` | 运行配置：模式/端口/allow-lan/ipv6/tun 等 | `clash.py configs` |
| `proxies` | 代理组列表（组名/类型/当前选中/可选数） | `clash.py proxies` |
| `proxies <组名>` | 单个组/节点详情（全部可选节点） | `clash.py proxies "🔰 选择节点"` |
| `proxies --all` | 全部代理（含普通节点） | |
| `test [组名]` | 延迟测试；不传测所有组 | `clash.py test "🔰 选择节点" --timeout 3000` |
| `rules [--filter 关键字] [--limit N]` | 规则列表（可按域名/代理过滤） | `clash.py rules --filter billibilli` |
| `connections [--top N]` | 连接统计：活跃数/累计流量/实时速度/TOP 连接 | `clash.py connections --top 10` |
| `memory` | 内存占用（流式接口，只取一帧快照） | `clash.py memory` |

### 轻写（免审批）

| 命令 | 说明 | 示例 |
| --- | --- | --- |
| `switch <组名> <节点>` | 切换代理组选中节点；节点支持关键字模糊匹配（唯一命中才切） | `clash.py switch "🔰 选择节点" "🇯🇵 免费-日本5"` |

### 影响全局 / 破坏性（🔒 需人工审批）

| 命令 | 说明 | 示例 |
| --- | --- | --- |
| `mode <rule\|global\|direct>` | 切换全局模式，影响**所有**流量走向 | `clash.py mode global` |
| `close <id\|all>` | 断开连接；`all` 会中断全部现有连接/传输 | `clash.py close all` |

> **这两条命令没有内置审批保护**，脚本会直接发请求、立即生效。是否弹窗确认取决于宿主：
> 带 governance/审批机制的宿主会拦一道，多数 CLI agent 默认直接执行。
> 交给自动流程之前，先确认当前宿主的行为；不确定就自己手动跑。

## 输出

所有命令输出 JSON（`ensure_ascii=False`），方便后续处理。

- `proxies`：`groups[]` 含 `name`/`type`/`now`(当前选中)/`options`(可选数)；`node_count` 是普通节点数。
- `connections`：若实例未开启连接统计（`connections=null`），会降级为只返回累计流量并附 `note` 提示。
- `test`：`results[]` 每项 `{group, delay, error}`，`delay:null`+`error` 表示该组当前节点测速超时/失败（免费节点常见）。

## 已知坑（实测 mihomo v1.19.30）

- **`/memory` 是流式接口**：持续推送快照永不结束，普通 `urlopen().read()` 会挂住直到超时（表现为命令卡死数分钟）。脚本已用 `api_first_line()` 只读第一帧后立即断开——**不要**改回普通读取。
- `/traffic` 同样是流式接口（未实现），如需实时流量要用 WebSocket/SSE 客户端。
- **`memory` 在开源版恒为 0 B**：`/memory` 接口只有 premium 内核才上报真实数据，开源版返回
  `inuse: 0` / `oslimit: 0`。脚本现在会在 stderr 打一行说明，避免被当成脚本或配置出错。
- 该实例 `/connections` 返回 `connections:null`（连接统计被关闭），脚本已优雅降级；若以后开启统计会自动显示 TOP 连接。
- 切换节点对 `Selector`/`URLTest`/`Fallback`/`LoadBalance`/`Relay` 组有效；纯 `Direct`/`Reject` 组不可切。
- 延迟测试的默认 URL 是 `http://www.gstatic.com/generate_204`；免费节点对谷歌系超时属正常，可用 `--url` 换测试目标。

## 故障排查

- `config.env 不存在` → 检查脚本上一级目录是否有 config.env。
- `连接失败: ...` → 检查 Clash 是否运行、`CLASH_URL` 端口（默认 external controller 9090）是否正确、网络是否可达。
- `HTTP 401/403` → `CLASH_SECRET` 错误或 external controller 未设 secret。
- `HTTP 404` → 组名/节点名拼写错误；用 `proxies --all` 查准确名字（含 Emoji）。
