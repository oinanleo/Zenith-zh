#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Zenith 汉化流水线。

核心约定：本脚本从不“保存对上游的修改”，每次都在官方源码之上现跑一遍。
  上游源码  +  dict.tsv（英文 -> 中文）  ==>  中文源码树 / APK

用法：
  apply.py extract   --repo upstream --out i18n/strings_en.tsv
  apply.py pending   --repo upstream --dict i18n/dict.tsv --out i18n/pending.txt
  apply.py apply     --repo upstream --dict i18n/dict.tsv --dest build/zh
                     [--owner <github 用户名> --reponame <仓库名>]
"""
import argparse
import os
import re
import shutil
import sys

KT_LITERAL = re.compile(r'"((?:[^"\\\n]|\\.)*)"')

# 明显不是界面的东西：日志、协议、正则、路径、格式串
SKIP_PATTERNS = [
    re.compile(r'^(?:[a-z0-9_.]+/)+[a-z0-9_.]+$', re.I),   # a/b/c
    re.compile(r'^[-A-Z0-9_]+$'),                           # TAG_NAME
    re.compile(r'^(?:[a-z]+://|content:|file:)'),
    re.compile(r'^\s*[%$]\d'),                              # 格式串开头
    re.compile(r'^[a-z_]+(?:_[a-z0-9]+)+$'),                # snake_case key
    re.compile(r'(?<![A-Za-z])(?:true|false|null)(?![A-Za-z])'),
    re.compile(r'^(?:[A-Za-z]{2,4}[-_][A-Za-z]{2,4})$'),
]

# 单字界面的白名单（没有空格的短词也可能是界面）
SHORT_WORDS = {
    'Cancel', 'Save', 'Delete', 'Clear', 'Close', 'Done', 'Edit', 'Retry', 'Skip',
    'Next', 'Back', 'Pause', 'Resume', 'Start', 'Stop', 'Locked', 'Unlocked',
    'Settings', 'Home', 'Today', 'Yesterday', 'Week', 'Month', 'Year', 'All',
    'Add', 'Remove', 'Reset', 'Enable', 'Disable', 'Allow', 'Deny', 'Share',
    'Export', 'Import', 'Copy', 'Paste', 'Rename', 'Search', 'Help', 'About',
    'On', 'Off', 'OK', 'Yes', 'No', 'Later', 'Never', 'Always', 'Custom',
    'Shield', 'Shields', 'Reward', 'Rewards', 'Routine', 'Routines', 'Focus',
    'Block', 'Blocked', 'Mute', 'Muted', 'Hidden', 'Visible', 'Pending',
    'Streak', 'Target', 'Limit', 'Usage', 'Graph', 'History', 'Details',
    'Confirm', 'Continue', 'Finish', 'Install', 'Update', 'Upgrade', 'Refresh',
}

LOG_HINT = re.compile(r'(?:Log\.[dviwe]|println|log\(|logger|Logs?\()\s*\(')

# 代码、SQL、JSON、日期格式等，不是界面文案
NOISE = [
    re.compile(r'(?i)^\s*(CREATE|SELECT|INSERT|UPDATE|DELETE|ALTER|PRAGMA|DROP)\b'),
    re.compile(r'\\"|\{|\}'),
    re.compile(r'\b(?:Locale\.|format\(|DateFormatter|SimpleDateFormat)\b'),
    # 日期格式串（必须整串只有格式记号，避免误伤含 mm/ss/dd 的普通句子）
    re.compile(r'^[\s,:/.-]*(?:MMM|yyyy|HH|mm|ss|dd|EEEE|d)[\s,:/.-]*$'),
    re.compile(r'\|'),
    re.compile(r'^(?:Zenith )?Log\b'),
]


def is_candidate(s):
    if not s or len(s) < 2:
        return False
    if not re.search(r'[A-Za-z]', s):
        return False
    if len(s) > 400:
        return False
    for p in SKIP_PATTERNS + NOISE:
        if p.search(s):
            return False
    if '\\n' in s or '%1$' in s or '%s' in s or '%d' in s:
        return True
    words = s.split()
    if len(words) >= 2 and re.search(r'[A-Za-z]{2,}', s):
        return True
    return True



UI_CONTEXT = re.compile(
    r'(?:Text\(|text\s*=\s*|title\s*=\s*|label\s*=\s*|name\s*=\s*|description\s*=\s*|'
    r'subtitle\s*=\s*|summary\s*=\s*|message\s*=\s*|contentDescription\s*=\s*|'
    r'PreferenceCategory\(|GroupHeader\(|fallbackContentDescriptions|'
    r'snackbar|Toast\s*\.|\.setContentTitle\(|\.setContentText\(|'
    r'placeholder\s*=\s*|supportingText\s*=\s*|headline\s*=\s*)\s*$'
)


def is_ui_context(src, pos):
    head = src[max(0, pos - 60):pos]
    return bool(UI_CONTEXT.search(head))

def iter_kt(repo):
    root = os.path.join(repo, 'app', 'src', 'main')
    for base, _, files in os.walk(root):
        for f in files:
            if f.endswith('.kt'):
                yield os.path.join(base, f)


def extract(repo):
    seen = {}
    for path in iter_kt(repo):
        src = open(path, encoding='utf-8', errors='ignore').read()
        rel = os.path.relpath(path, repo)
        for m in KT_LITERAL.finditer(src):
            lit = m.group(1)
            if not is_candidate(lit):
                continue
            # 落在 Log/println 行里的跳过
            line_start = src.rfind('\n', 0, m.start()) + 1
            line = src[line_start: src.find('\n', m.start())]
            if LOG_HINT.search(line) and 'Text(' not in line:
                continue
            if ' ' not in lit.strip() and not is_ui_context(src, m.start()):
                continue
            rec = seen.setdefault(lit, {'n': 0, 'files': set()})
            rec['n'] += 1
            rec['files'].add(rel)
    return seen



# 被当成“机器值”用的字面量（比较、键名、枚举），替换会破坏逻辑
PROTECT = [
    re.compile(r'(?:==|!=)\s*"([^"]*)"'),
    re.compile(r'"([^"]*)"\s*(?:==|!=)'),
    re.compile(r'(?:startsWith|endsWith|contains|equals|getString|getBoolean|getInt|getLong|getStringSet|put|remove|has|removeFirstOccurrence|indexOf)\s*\(\s*"([^"]*)"'),
    re.compile(r'"([^"]*)"\s*->'),
    # 导航路由：createRoute("Features") 这类是路由键，不是界面文字
    re.compile(r'createRoute\s*\(\s*"([^"]*)"'),
    re.compile(r'route\s*==\s*"([^"]*)"'),
    re.compile(r'route\.startsWith\s*\(\s*"([^"]*)"'),
]


def protected_literals(src):
    out = set()
    for p in PROTECT:
        for m in p.finditer(src):
            out.add(m.group(1))
    return out


def load_skip(path):
    if not os.path.exists(path):
        return set()
    return {l.rstrip('\n') for l in open(path, encoding='utf-8')
            if l.strip() and not (l.startswith('#') and '\t' not in l and len(l.strip()) < 80)}


def load_rules(path):
    """数量词这类程序生成的文案走规则，不占词典。"""
    out = []
    if not os.path.exists(path):
        return out
    for line in open(path, encoding='utf-8'):
        if not line.strip() or (line.startswith('#') and '\t' not in line):
            continue
        parts = line.rstrip('\n').split('\t')
        if len(parts) >= 2 and parts[1].strip():
            out.append((re.compile(parts[0]), parts[1]))
    return out


def load_dict(path):
    d = {}
    if not os.path.exists(path):
        return d
    for line in open(path, encoding='utf-8'):
        if not line.strip() or (line.startswith('#') and '\t' not in line):
            continue
        parts = line.rstrip('\n').split('\t')
        if len(parts) < 2:
            continue
        en, zh = parts[0], parts[1]
        scope = parts[2] if len(parts) > 2 else ''
        force = en.startswith('!')
        if force:
            en = en[1:]
        if zh.strip():
            d[en] = (zh, scope + ('\x00force' if force else ''))
    return d


def cmd_extract(args):
    seen = extract(args.repo)
    rows = sorted(seen.items(), key=lambda kv: (-kv[1]['n'], kv[0]))
    with open(args.out, 'w', encoding='utf-8') as f:
        f.write('# 英文原文\t出现次数\t示例文件\n')
        for lit, rec in rows:
            one = lit.replace('\\n', ' ').replace('\t', ' ')
            f.write(f"{one}\t{rec['n']}\t{sorted(rec['files'])[0]}\n")
    print(f'候选字符串 {len(rows)} 条 -> {args.out}')


def cmd_pending(args):
    seen = extract(args.repo)
    d = load_dict(args.dict)
    rules = load_rules(args.rules)

    skip = load_skip(args.skip)

    def covered(k):
        if k in d or k in skip:
            return True
        return any(rx.match(k) for rx, _ in rules)

    missing = [k for k in seen if not covered(k)]
    missing.sort(key=lambda k: (-seen[k]['n'], k))
    with open(args.out, 'w', encoding='utf-8') as f:
        f.write(f'# 待译 {len(missing)} 条（本版没翻到，会显示英文）\n')
        for k in missing:
            f.write(f"{k}\t{seen[k]['n']}\t{sorted(seen[k]['files'])[0]}\n")
    print(f'已译 {len(seen) - len(missing)}/{len(seen)}，待译 {len(missing)} -> {args.out}')


def patch_source(repo_out, d, owner=None, reponame=None, rules=None):
    changed = 0
    skipped = set()
    for path in iter_kt(repo_out):
        src = open(path, encoding='utf-8', errors='ignore').read()
        orig = src
        rel = os.path.relpath(path, repo_out)
        protect = protected_literals(src)
        if rules:
            extra = {}
            for m in KT_LITERAL.finditer(src):
                lit = m.group(1)
                if lit in d or not is_candidate(lit):
                    continue
                for rx, tpl in rules:
                    mm = rx.match(lit)
                    if mm:
                        extra[lit] = (mm.expand(tpl), '')
                        break
            for k, v in extra.items():
                d.setdefault(k, v)
        for en, (zh, scope) in sorted(d.items(), key=lambda kv: -len(kv[0])):
            force = '\x00force' in scope
            scope = scope.replace('\x00force', '')
            if scope and not rel.startswith(scope):
                continue
            if en in protect and not force:
                skipped.add(en)
                continue
            needle = f'"{en}"'
            if needle in src:
                src = src.replace(needle, f'"{zh}"')
        if owner and reponame:
            # 应用内更新器指向我们自己的仓库，否则会把中文版“更新”回英文版
            src = src.replace('repos/1372Slash/Zenith', f'repos/{owner}/{reponame}')
            src = re.sub(r'1372Slash/Zenith', f'{owner}/{reponame}', src)
        if src != orig:
            open(path, 'w', encoding='utf-8').write(src)
            changed += 1
    if skipped:
        print(f'  受保护未替换：{", ".join(sorted(skipped))}')
    return changed


def write_strings_xml(repo_out, d):
    src_xml = os.path.join(repo_out, 'app/src/main/res/values/strings.xml')
    if not os.path.exists(src_xml):
        return 0
    raw = open(src_xml, encoding='utf-8').read()

    def sub(m):
        name, body = m.group(1), m.group(2)
        if body in d:
            return m.group(0).replace(f'>{body}<', f'>{d[body][0]}<')
        return m.group(0)

    out = re.sub(r'<string name="([^"]+)"[^>]*>(.*?)</string>', sub, raw, flags=re.S)
    out = out.replace('<!--', '<!--', 1)
    out = out.replace('<resources>', '<resources xmlns:tools="http://schemas.android.com/tools" tools:locale="zh">', 1)
    dest_dir = os.path.join(repo_out, 'app/src/main/res/values-zh-rCN')
    os.makedirs(dest_dir, exist_ok=True)
    open(os.path.join(dest_dir, 'strings.xml'), 'w', encoding='utf-8').write(out)
    translated = sum(1 for m in re.finditer(r'<string name="([^"]+)"[^>]*>(.*?)</string>', raw, flags=re.S) if m.group(2) in d)
    return translated


def cmd_apply(args):
    d = load_dict(args.dict)
    rules = load_rules(args.rules)
    if os.path.exists(args.dest):
        shutil.rmtree(args.dest)
    shutil.copytree(args.repo, args.dest, ignore=shutil.ignore_patterns('.git', 'build', '.gradle'))
    n = patch_source(args.dest, d, args.owner, args.reponame, rules)
    s = write_strings_xml(args.dest, d)
    print(f'改了 {n} 个 Kotlin 文件，strings.xml 译了 {s} 条，输出 -> {args.dest}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=['extract', 'pending', 'apply'])
    ap.add_argument('--repo', default='upstream')
    ap.add_argument('--dict', default='i18n/dict.tsv')
    ap.add_argument('--rules', default='i18n/rules.tsv')
    ap.add_argument('--skip', default='i18n/skip.txt')
    ap.add_argument('--out', default='i18n/strings_en.tsv')
    ap.add_argument('--dest', default='build/zh')
    ap.add_argument('--owner')
    ap.add_argument('--reponame')
    a = ap.parse_args()
    {'extract': cmd_extract, 'pending': cmd_pending, 'apply': cmd_apply}[a.cmd](a)


if __name__ == '__main__':
    main()
