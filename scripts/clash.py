#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Clash / Mihomo external controller API 客户端。

凭据从 skill 目录下的 config.env 读取（CLASH_URL / CLASH_SECRET）。
认证: Authorization: Bearer <secret>。secret 为静态值，无过期/续期问题，
脚本每次调用自动读取配置。纯标准库实现，零依赖。

注意：mode / close 属于影响全局或破坏性操作，QwenPaw governance 已配置
ask 审批规则，需用户人工确认才会真正执行。
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_FILE = os.path.join(SKILL_DIR, 'config.env')
TIMEOUT = 15
TEST_URL = 'http://www.gstatic.com/generate_204'

GROUP_TYPES = ('Selector', 'URLTest', 'Fallback', 'LoadBalance', 'Relay')


class ClashError(Exception):
    pass


# ---------- 配置 / API ----------

def load_config():
    cfg = {}
    try:
        with open(CONFIG_FILE, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                k, v = line.split('=', 1)
                cfg[k.strip()] = v.strip().strip('"').strip("'")
    except FileNotFoundError:
        raise ClashError(f'config.env 不存在: {CONFIG_FILE}')
    missing = [k for k in ('CLASH_URL', 'CLASH_SECRET') if k not in cfg]
    if missing:
        raise ClashError(f'config.env 缺少字段: {", ".join(missing)}')
    return cfg


def api(cfg, path, method='GET', body=None):
    base = cfg['CLASH_URL'].rstrip('/')
    headers = {'Authorization': f"Bearer {cfg['CLASH_SECRET']}"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers['Content-Type'] = 'application/json'
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        resp = urllib.request.urlopen(req, timeout=TIMEOUT)
        raw = resp.read()
        try:
            return json.loads(raw.decode('utf-8', 'replace'))
        except json.JSONDecodeError:
            return raw.decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        detail = e.read().decode('utf-8', 'replace')[:200]
        raise ClashError(f'{method} {path} HTTP {e.code}: {detail}')
    except urllib.error.URLError as e:
        raise ClashError(f'连接失败: {e.reason}')


def api_first_line(cfg, path):
    """流式接口（/memory、/traffic 会持续推送）只读第一行快照后立即断开。"""
    base = cfg['CLASH_URL'].rstrip('/')
    req = urllib.request.Request(base + path, headers={'Authorization': f"Bearer {cfg['CLASH_SECRET']}"})
    try:
        resp = urllib.request.urlopen(req, timeout=5)
        try:
            line = resp.readline()
        finally:
            resp.close()  # 关键：立即断开，避免一直等流
        if not line:
            raise ClashError(f'{path} 无数据返回')
        try:
            return json.loads(line.decode('utf-8', 'replace'))
        except json.JSONDecodeError:
            return line.decode('utf-8', 'replace').strip()
    except urllib.error.HTTPError as e:
        detail = e.read().decode('utf-8', 'replace')[:200]
        raise ClashError(f'GET {path} HTTP {e.code}: {detail}')
    except urllib.error.URLError as e:
        raise ClashError(f'连接失败: {e.reason}')


def eq(s):
    return urllib.parse.quote(s, safe='')


def human(n):
    """字节数转可读字符串。"""
    try:
        n = float(n)
    except (TypeError, ValueError):
        return str(n)
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if n < 1024 or unit == 'TB':
            return f'{n:.1f} {unit}' if unit != 'B' else f'{int(n)} B'
        n /= 1024
    return f'{n:.1f} TB'


# ---------- 子命令 ----------

def cmd_version(cfg, args):
    v = api(cfg, '/version')
    if isinstance(v, str):
        return {'version': v}
    return {
        'version': v.get('version', ''),
        'meta': v.get('meta', False),
        'premium': v.get('premium', False),
        'mihomo': v.get('mihomo', False),
        'buildTime': v.get('buildTime', ''),
    }


def cmd_configs(cfg, args):
    c = api(cfg, '/configs')
    keys = ('port', 'socks-port', 'mixed-port', 'redir-port', 'tproxy-port',
            'allow-lan', 'mode', 'log-level', 'ipv6', 'tun', 'bind-address')
    out = {k: c.get(k) for k in keys if k in c}
    out['_raw_keys'] = sorted(c.keys())
    return out


def cmd_mode(cfg, args):
    m = args.mode.lower()
    if m not in ('rule', 'global', 'direct'):
        raise ClashError(f'非法模式 {args.mode}，可选: rule/global/direct')
    before = api(cfg, '/configs').get('mode')
    api(cfg, '/configs', method='PATCH', body={'mode': m})
    return {'before': before, 'after': m, 'result': 'Ok.'}


def cmd_proxies(cfg, args):
    data = api(cfg, '/proxies')
    proxies = data.get('proxies', {})
    all_proxies = []
    groups = []
    for name, p in sorted(proxies.items()):
        entry = {
            'name': name,
            'type': p.get('type', ''),
            'now': p.get('now'),
            'alive': p.get('alive'),
            'history': p.get('history', []),
            'options': len(p.get('all', [])) if p.get('all') else None,
        }
        all_proxies.append(entry)
        if p.get('type') in GROUP_TYPES:
            groups.append(entry)
    if args.name:
        target = args.name
        if target in proxies:
            p = proxies[target]
            return {
                'name': target,
                'type': p.get('type'),
                'now': p.get('now'),
                'all': p.get('all', []),
                'alive': p.get('alive'),
                'history': p.get('history', []),
            }
        raise ClashError(f'代理组/节点不存在: {target}')
    if args.all:
        return {'groups': groups, 'proxies': all_proxies}
    return {'groups': groups, 'group_count': len(groups),
            'node_count': len(all_proxies) - len(groups)}


def cmd_switch(cfg, args):
    proxies = api(cfg, '/proxies').get('proxies', {})
    if args.group not in proxies:
        raise ClashError(f'代理组不存在: {args.group}')
    group = proxies[args.group]
    if group.get('type') not in GROUP_TYPES:
        raise ClashError(f'{args.group} 不是可选组（type={group.get("type")}）')
    if args.node not in (group.get('all') or []):
        # 允许按关键字模糊匹配组内节点
        hits = [n for n in (group.get('all') or []) if args.node.lower() in n.lower()]
        if len(hits) == 1:
            args.node = hits[0]
        elif len(hits) > 1:
            raise ClashError(f'节点关键字 "{args.node}" 命中多个: {hits}')
        else:
            raise ClashError(f'组 {args.group} 中找不到节点: {args.node}')
    before = group.get('now')
    api(cfg, f'/proxies/{eq(args.group)}', method='PUT', body={'name': args.node})
    return {'group': args.group, 'before': before, 'after': args.node, 'result': 'Ok.'}


def cmd_test(cfg, args):
    if args.name:
        names = [args.name]
    else:
        proxies = api(cfg, '/proxies').get('proxies', {})
        names = [n for n, p in sorted(proxies.items()) if p.get('type') in GROUP_TYPES]
    if not names:
        return {'result': 'no group found'}
    timeout = args.timeout or 5000
    results = []
    for name in names:
        params = urllib.parse.urlencode({'timeout': timeout, 'url': args.url or TEST_URL})
        try:
            d = api(cfg, f'/proxies/{eq(name)}/delay?{params}')
            results.append({'group': name, 'delay': d.get('delay'), 'error': d.get('message')})
        except ClashError as e:
            results.append({'group': name, 'delay': None, 'error': str(e)})
    return {'test_url': args.url or TEST_URL, 'results': results}


def cmd_rules(cfg, args):
    data = api(cfg, '/rules')
    rules = data.get('rules', [])
    out = []
    for r in rules:
        out.append({'type': r.get('type'), 'payload': r.get('payload'),
                    'proxy': r.get('proxy')})
    if args.filter:
        fl = args.filter.lower()
        out = [r for r in out if fl in r['type'].lower() or fl in r['payload'].lower()
               or fl in (r['proxy'] or '').lower()]
    if args.limit:
        out = out[: args.limit]
    return {'count': len(out), 'rules': out}


def cmd_connections(cfg, args):
    data = api(cfg, '/connections')
    conns = data.get('connections') or []
    dl_total = data.get('downloadTotal', 0)
    ul_total = data.get('uploadTotal', 0)
    if not conns:
        # 实例可能关闭了连接统计（connections 为 null）
        return {'note': '该实例未开启连接统计（connections=null），仅返回累计流量',
                'downloadTotal': human(dl_total), 'uploadTotal': human(ul_total),
                'active_connections': 0, 'transferring': 0,
                'downloadSpeed': '0 B/s', 'uploadSpeed': '0 B/s', 'top_by_speed': []}
    active = [c for c in conns if c.get('downloadSpeed') or c.get('uploadSpeed')]
    meta = {
        'active_connections': len(conns),
        'transferring': len(active),
        'downloadTotal': human(dl_total),
        'uploadTotal': human(ul_total),
        'downloadSpeed': human(sum(c.get('downloadSpeed', 0) for c in conns)) + '/s',
        'uploadSpeed': human(sum(c.get('uploadSpeed', 0) for c in conns)) + '/s',
    }
    top = sorted(conns, key=lambda c: c.get('downloadSpeed', 0), reverse=True)[: (args.top or 10)]
    top_out = []
    for c in top:
        md = c.get('metadata', {})
        top_out.append({
            'id': c.get('id'),
            'host': md.get('host') or md.get('destinationIP', ''),
            'dest': f"{md.get('destinationIP', '')}:{md.get('destinationPort', '')}",
            'chain': c.get('chains', []),
            'rule': c.get('rule'),
            'dl': human(c.get('downloadSpeed', 0)) + '/s',
            'ul': human(c.get('uploadSpeed', 0)) + '/s',
            'total': human(c.get('download', 0)),
        })
    meta['top_by_speed'] = top_out
    return meta


def cmd_close(cfg, args):
    if args.target == 'all':
        api(cfg, '/connections', method='DELETE')
        return {'closed': 'all', 'result': 'Ok.'}
    api(cfg, f'/connections/{eq(args.target)}', method='DELETE')
    return {'closed': args.target, 'result': 'Ok.'}


def cmd_memory(cfg, args):
    m = api_first_line(cfg, '/memory')
    if isinstance(m, dict):
        out = {'inuse': human(m.get('inuse', 0)),
               'oslimit': human(m.get('oslimit', 0))}
        if out['inuse'] == '0 B' and out['oslimit'] == '0 B':
            print('注：内核未上报内存数据。开源版 mihomo 的 /memory 恒返回 0，'
                  '只有 premium 版才有真实值；这不是脚本或配置出错。', file=sys.stderr)
        return out
    return {'raw': m}


# ---------- main ----------

def main():
    p = argparse.ArgumentParser(prog='clash', description='Clash/Mihomo external controller 客户端')
    sub = p.add_subparsers(dest='cmd', required=True)

    sub.add_parser('version', help='版本信息')
    sub.add_parser('configs', help='当前运行配置（模式/端口/allow-lan 等）')

    sp = sub.add_parser('mode', help='切换全局模式（rule/global/direct）【需审批】')
    sp.add_argument('mode', help='rule | global | direct')

    sp = sub.add_parser('proxies', help='列出代理组与节点')
    sp.add_argument('name', nargs='?', help='指定组/节点名查看详情')
    sp.add_argument('--all', action='store_true', help='列出全部（含普通节点）')

    sp = sub.add_parser('switch', help='切换代理组选中节点')
    sp.add_argument('group', help='代理组名（可用 --list 查看）')
    sp.add_argument('node', help='目标节点名或关键字')

    sp = sub.add_parser('test', help='延迟测试（默认测所有组）')
    sp.add_argument('name', nargs='?', help='指定组/节点测延迟')
    sp.add_argument('--url', help=f'测试 URL（默认 {TEST_URL}）')
    sp.add_argument('--timeout', type=int, help='超时毫秒（默认 5000）')

    sp = sub.add_parser('rules', help='规则列表')
    sp.add_argument('--filter', help='按关键字过滤（类型/payload/代理）')
    sp.add_argument('--limit', type=int, help='只显示前 N 条')

    sp = sub.add_parser('connections', help='当前连接统计（活跃数/总流量/TOP 连接）')
    sp.add_argument('--top', type=int, help='TOP 条数（默认 10）')

    sp = sub.add_parser('close', help='断开连接（all 或指定 id）【需审批】')
    sp.add_argument('target', help='连接 id 或 all')

    sub.add_parser('memory', help='内存占用')

    args = p.parse_args()
    cfg = load_config()
    try:
        if args.cmd == 'version':
            out = cmd_version(cfg, args)
        elif args.cmd == 'configs':
            out = cmd_configs(cfg, args)
        elif args.cmd == 'mode':
            out = cmd_mode(cfg, args)
        elif args.cmd == 'proxies':
            out = cmd_proxies(cfg, args)
        elif args.cmd == 'switch':
            out = cmd_switch(cfg, args)
        elif args.cmd == 'test':
            out = cmd_test(cfg, args)
        elif args.cmd == 'rules':
            out = cmd_rules(cfg, args)
        elif args.cmd == 'connections':
            out = cmd_connections(cfg, args)
        elif args.cmd == 'close':
            out = cmd_close(cfg, args)
        elif args.cmd == 'memory':
            out = cmd_memory(cfg, args)
        else:
            raise ClashError(f'未知命令: {args.cmd}')
        print(json.dumps(out, ensure_ascii=False, indent=2))
    except ClashError as e:
        print(f'错误: {e}', file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
