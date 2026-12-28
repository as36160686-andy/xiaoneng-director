# -*- coding: utf-8 -*-
"""立项锁台账机检（xiaoneng-duanju 精简版）· v1.6.11

为什么存在：把「九项锁必须由用户勾选」变成机器可判定的断言。
没有 src=user 的凭证行 = FAIL，代填在物理上过不了交付门。

两种用法：
    python check_locks.py <项目文件.md>          # 检查 md 里的 LOCK-LEDGER 块
    python check_locks.py --format               # 打印台账模板
    python check_locks.py --self-test            # 正向/负向自测
    validate.py 通过 audit_text(text) 直接检查 data.py 的 LOCK_LEDGER 常量。

兼容两种台账写法（与 V8 check_locks.py 互通）：
  A) <!-- LOCK-LEDGER:BEGIN -->
     [LOCK] name=SRC | value=改编 | src=user | ev=勾选「改编」 | ts=2026-01-01T09:00
     <!-- LOCK-LEDGER:END -->
  B) <!-- LOCK-LEDGER -->
     - [LOCK] SRC = 改编 [src=user, 原文="改编", ts=2026-01-01]
     <!-- /LOCK-LEDGER -->

九项必填：SRC / MODEL / ASPECT / DELIVERY / SEAM / CHAR_BOARD / SCENE / STYLE / CONFIRM

判定：
  L1 台账块在位      L2 九项齐全        L3 src=user（禁 default/agent/infer/preset）
  L4 ev 是用户凭证   L5 ts 日期在位     L6 值域合法（本管线口径）
  L7 无重复锁项
"""
import os
import re
import sys

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

BEGIN_MARKS = ('<!-- LOCK-LEDGER:BEGIN -->', '<!-- LOCK-LEDGER -->')
END_MARKS = ('<!-- LOCK-LEDGER:END -->', '<!-- /LOCK-LEDGER -->')

# 规范名 → 别名（单字母只在完全相等时命中，避免子串误判）
NINE = (
    ('SRC',        ('SRC', '素材来源')),
    ('MODEL',      ('MODEL', '视频模型', '模型版本')),
    ('ASPECT',     ('ASPECT', '画幅', '成片画幅')),
    ('DELIVERY',   ('DELIVERY', '交付', '交付形态')),
    ('SEAM',       ('SEAM', '段缝', '段缝衔接')),
    ('CHAR_BOARD', ('CHAR_BOARD', '板式', '角色资产板式')),
    ('SCENE',      ('SCENE', '场景方案', '场景')),
    ('STYLE',      ('STYLE', '画风', '画风锁')),
    ('CONFIRM',    ('CONFIRM', '确认策略', '确认')),
)

BAD_SRC = ('default', 'agent', 'infer', 'inferred', 'preset', 'auto', 'assume')
FORBIDDEN_EV = ('按默认走', '默认值走', '按默认执行', '自行判定', '未问用户', '未弹卡', '推断得出', '假设', '推测')
EVIDENCE_MARKS = ('「', '」', '"', '"', '勾选', '用户回', '用户原话', '用户指定', '用户确认', '原文=')

# 本管线固定项的值域（防乱填；只判格式，不判凭证真伪）
VALUE_RULES = {
    'SRC':        ('原创', '改编', '对标', '热点'),
    'MODEL':      ('H3', 'REF2VA', 'MINIMAX'),
    'ASPECT':     ('16:9', '9:16'),
    'DELIVERY':   ('HTML', '看板', 'MD'),
    'SEAM':       ('定格', '硬切', '空镜', '转场', '承接'),
    'CHAR_BOARD': ('五视图', '四格', '3:4', '3：4'),
    'SCENE':      ('镜头视角', '空镜', '母版'),
    'STYLE':      ('写实', '实拍'),
    'CONFIRM':    ('自动', '逐批'),
}

TEMPLATE = """<!-- LOCK-LEDGER:BEGIN -->
[LOCK] name=SRC | value=改编 | src=user | ev=卡片勾选「改编（需原著）」 | ts=2026-01-01T09:00
[LOCK] name=MODEL | value=MiniMax H3 V8 Ref2VA | src=user | ev=卡片勾选「MiniMax H3 V8 Ref2VA（固定）」 | ts=2026-01-01T09:00
[LOCK] name=ASPECT | value=16:9 | src=user | ev=卡片勾选「16:9 横屏」 | ts=2026-01-01T09:00
[LOCK] name=DELIVERY | value=单文件 HTML 工作台 | src=user | ev=卡片勾选「单文件 HTML 工作台（固定）」 | ts=2026-01-01T09:00
[LOCK] name=SEAM | value=末 0.5 秒定格收势 | src=user | ev=卡片勾选「末 0.5 秒定格收势」 | ts=2026-01-01T09:00
[LOCK] name=CHAR_BOARD | value=16:9 横屏 5 View 三分区五视图 | src=user | ev=卡片勾选「16:9 横屏 5 View 三分区五视图（固定）」 | ts=2026-01-01T09:00
[LOCK] name=SCENE | value=镜头视角空镜一张 | src=user | ev=卡片勾选「场景只出镜头视角空镜（固定）」 | ts=2026-01-01T09:00
[LOCK] name=STYLE | value=真实写实风格 | src=user | ev=卡片勾选「真实写实风格（固定）」 | ts=2026-01-01T09:00
[LOCK] name=CONFIRM | value=自动续跑 | src=user | ev=卡片勾选「自动续跑」 | ts=2026-01-01T09:00
<!-- LOCK-LEDGER:END -->"""


def _parse_rows(block):
    """把两种台账写法统一解析成 [{name, value, src, ev, ts}, ...]。"""
    rows = []
    for line in block.splitlines():
        line = line.strip()
        if '[LOCK]' not in line:
            continue
        body = line.split('[LOCK]', 1)[1].strip()
        row = {}
        # 写法 B：- [LOCK] SRC = 改编 [src=user, 原文="改编", ts=...]
        m = re.match(r'^([\w\u4e00-\u9fff]+)\s*=\s*(.*?)\s*\[(.+)\]\s*$', body)
        if m and '=' in m.group(3):
            row['name'] = m.group(1)
            row['value'] = m.group(2).strip()
            for part in m.group(3).split(','):
                if '=' in part:
                    k, v = part.split('=', 1)
                    row[k.strip().lower()] = v.strip().strip('"').strip('"')
        else:
            # 写法 A：name=SRC | value=改编 | src=user | ev=... | ts=...
            for part in body.split('|'):
                if '=' in part:
                    k, v = part.split('=', 1)
                    row[k.strip().lower()] = v.strip()
        if row:
            rows.append(row)
    return rows


def _match_name(row_name, aliases):
    n = (row_name or '').strip().upper()
    for a in aliases:
        if n == a.upper():
            return True
    for a in aliases:
        if len(a) >= 2 and a.upper() in n:
            return True
    return False


def audit_text(text):
    """返回 (passed, fails, warns)。text 为含台账块的任意文本。"""
    passed, fails, warns = [], [], []
    begin = next((m for m in BEGIN_MARKS if m in text), None)
    end = next((m for m in END_MARKS if m in text), None)
    if not begin or not end:
        fails.append('L1 缺 LOCK-LEDGER 台账块（开工须逐项弹卡，写入 BEGIN/END 块）——无台账=无法证明来自用户，视为代填')
        return passed, fails, warns
    block = text[text.index(begin) + len(begin):text.index(end)]
    rows = _parse_rows(block)
    if not rows:
        fails.append('L1 台账块为空（BEGIN/END 之间无 [LOCK] 行）')
        return passed, fails, warns

    seen = {}
    for r in rows:
        nm = (r.get('name') or '').strip()
        if nm in seen:
            fails.append('L7 锁项重复 `%s`（后写覆盖前写=静默改锁）' % nm)
        seen[nm] = seen.get(nm, 0) + 1

    for canonical, aliases in NINE:
        hit = next((r for r in rows if _match_name(r.get('name'), aliases)), None)
        if hit is None:
            fails.append('L2 缺锁项 `%s`：台账里没有这一行（九项必填）' % canonical)
            continue
        src = (hit.get('src') or '').strip().lower()
        ev = (hit.get('ev') or hit.get('原文') or hit.get('凭证') or '').strip()
        ts = (hit.get('ts') or '').strip()
        val = (hit.get('value') or '').strip()

        # L3 来源
        if src != 'user':
            fails.append('L3 `%s` 来源非 user（src=%s）——锁值只能来自用户勾选/原话，禁止 %s'
                         % (canonical, src or '空', '/'.join(BAD_SRC)))
        else:
            passed.append('L3 `%s` src=user' % canonical)

        # L4 凭证
        if not ev:
            fails.append('L4 `%s` 缺用户凭证 ev（须照抄勾选原文/用户回话）' % canonical)
        else:
            bad = [t for t in FORBIDDEN_EV if t in ev]
            if bad:
                fails.append('L4 `%s` 凭证含代填词 %s（ev=%s）' % (canonical, bad, ev))
            elif not any(m in ev for m in EVIDENCE_MARKS):
                fails.append('L4 `%s` 凭证不像用户证据（ev=%s）：须含「」/引号/勾选/用户回/原文= 之一' % (canonical, ev))
            else:
                passed.append('L4 `%s` 凭证在位' % canonical)

        # L5 时间戳
        if not re.search(r'\d{4}-\d{2}-\d{2}', ts):
            fails.append('L5 `%s` 缺时间戳 ts（YYYY-MM-DD 或 ISO）' % canonical)

        # L6 值域（兼容带选项前缀，但须命中本管线合法词）
        rules = VALUE_RULES[canonical]
        probe = val.upper() if canonical == 'MODEL' else val
        if not any(k in probe for k in rules):
            fails.append('L6 `%s` 值非法（value=%s）：须含 %s 之一' % (canonical, val, '/'.join(rules)))

    if not fails:
        passed.append('立项锁台账机检通过（9 项锁齐全 · 全部 src=user · 带用户凭证与时间戳）')
    return passed, fails, warns


def template():
    return TEMPLATE


def _self_test():
    ok = audit_text(TEMPLATE)
    bad_src = audit_text(TEMPLATE.replace('src=user', 'src=default', 1))
    no_block = audit_text('# 立项包\n| 锁 | 值 |\n|---|---|\n| A | 默认 |')
    missing = audit_text(TEMPLATE.replace('[LOCK] name=SRC', '[LOCK] name=XXX', 1))
    cases = [
        ('正常台账应 PASS', not ok[1]),
        ('src=default 应 FAIL', any('L3' in x for x in bad_src[1])),
        ('无台账块应 FAIL', any('L1' in x for x in no_block[1])),
        ('缺 SRC 应 FAIL', any('L2' in x for x in missing[1])),
    ]
    for name, good in cases:
        print(('[+] ' if good else '[-] ') + name)
    return 0 if all(g for _, g in cases) else 1


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    flags = {a for a in sys.argv[1:] if a.startswith('--')}
    if '--format' in flags:
        print(TEMPLATE)
        return 0
    if '--self-test' in flags:
        return _self_test()
    if not args:
        print('用法：python check_locks.py <项目文件.md> | --format | --self-test')
        return 2
    path = args[0]
    if not os.path.exists(path):
        print('[!] 文件不存在：%s' % path)
        return 2
    p, f, w = audit_text(open(path, encoding='utf-8').read())
    for x in p:
        print('[+] ' + x)
    for x in w:
        print('[~] ' + x)
    for x in f:
        print('[-] ' + x)
    print('\n=== 立项锁机检：%s ===' % os.path.basename(path))
    print('PASS %d · WARN %d · FAIL %d' % (len(p), len(w), len(f)))
    if f:
        print('[-] FAILED —— 锁未取得用户凭证，禁止进入写剧本及之后任何阶段')
        return 1
    print('[+] PASSED')
    return 0


if __name__ == '__main__':
    sys.exit(main())
