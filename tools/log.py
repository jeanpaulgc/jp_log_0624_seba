#!/usr/bin/env python3
"""Daily logger for data.json. Run from the repo root.

  log.py sleep PASTE.txt --date 2026-12-22 --weight 153.4   opens the day, closes yesterday
  log.py food  --date D "Name|cal|pro|sodium|conf|grams"    sodium, conf, grams optional
  log.py again --date D "part of a name" [...]              re-logs the latest matching entry
  log.py close --date D
  log.py stats [--date D]                                   averages and records, computed
  log.py check                                              validates the whole file
Add --dry to any command to print without saving.
"""
import argparse, json, re, sys
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

P = 'data.json'
COFFEE = {"name": "Café con leche — 1¼ cup 2% milk, Splenda", "cal": 150, "pro": 10, "sodium": 130, "sodEst": True, "conf": "high"}
ROW = re.compile(r'(Core|Deep|REM|Awake|In Bed)\s+(\d+:\d\d [AP]M)-(\d+:\d\d [AP]M)')

def load(): return json.load(open(P, encoding='utf-8'))
def day_total(d, k): return sum(f.get(k) or 0 for f in d.get('food', []))
def shift(k, n): return str(date.fromisoformat(k) + timedelta(n))
def mins(a, b):
    f = lambda s: datetime.strptime(s, '%I:%M %p')
    return int((f(b) - f(a)).total_seconds() // 60) % 1440

def parse_sleep(text):
    rows = ROW.findall(re.sub(r'[^\S\n]+', ' ', text))
    beds = [i for i, r in enumerate(rows) if r[0] == 'In Bed']
    if not beds: sys.exit('STOP: no "In Bed" row')
    i = beds[-1]; bed = rows[i]
    night = rows[i + 1:]
    # the first Awake row can be sorted just above its own In Bed row
    if i and rows[i - 1][0] != 'In Bed' and rows[i - 1][1] == bed[1]: night = [rows[i - 1]] + night
    t = dict(Awake=0, Core=0, Deep=0, REM=0)
    gaps = [(a[2], b[1]) for a, b in zip(night, night[1:]) if a[2] != b[1]]
    for s, a, b in night: t[s] += mins(a, b)
    window = mins(bed[1], bed[2]); total = sum(t.values())
    if gaps or total != window:
        sys.exit(f'STOP: rows add to {total} min, In Bed is {window}. Gaps or overlaps: {gaps[:5]}. Merge by hand (two sources or a clock change).')
    return dict(asleep=total - t['Awake'], inBed=total, awake=t['Awake'], rem=t['REM'], light=t['Core'], deep=t['Deep']), bed

def stats(D, k):
    days = D['days']; W = {x: v['weight'] for x, v in days.items() if 'weight' in v and x <= k}
    win = lambda e: [shift(e, -n) for n in range(7)]
    def avg7(e):
        w = [W[x] for x in win(e) if x in W]; return (sum(w) / len(w), len(w)) if w else (None, 0)
    a, n = avg7(k)
    if a: print(f'7-day avg {a:.2f} ({n} weigh-ins)')
    full = [(avg7(x)[0], x) for x in W if avg7(x)[1] == 7]
    if full: print('lowest full 7-day avg %.2f on %s' % min(full))
    lo = min(W, key=lambda x: (W[x], x)); print(f'lowest weigh-in {W[lo]} on {lo}; last: ' + ', '.join(f'{x[5:]} {W[x]}' for x in sorted(W)[-7:]))
    c = [(x, day_total(days[x], 'cal'), day_total(days[x], 'pro')) for x in win(k) if x in days and not days[x].get('partial') and len(days[x].get('food', [])) > 1]
    if c: print(f'closed days {len(c)}: avg {sum(x[1] for x in c)/len(c):.0f} cal, {sum(x[2] for x in c)/len(c):.0f} g; ' + ', '.join(f'{x[0][5:]} {x[1]}/{x[2]}' for x in reversed(c)))
    s = [days[x]['sleep']['asleep'] for x in win(k) if 'sleep' in days.get(x, {})]
    if s: m = round(sum(s) / len(s)); print(f'sleep avg {m//60}h{m%60:02d} over {len(s)} nights')
    last = {}
    for x in sorted(days):
        if x <= k:
            for t in days[x].get('training', []): last[t['type']] = x
    print('last trained: ' + ', '.join(f'{t} {last[t]}' for t in ('Strength A', 'Strength B', 'Cindy') if t in last))
    print('open days: ' + (', '.join(x for x in sorted(days) if x < k and days[x].get('partial')) or 'none'))

def check(D):
    bad = []
    for k, d in sorted(D['days'].items()):
        s = d.get('sleep')
        if s and abs(s['rem'] + s['light'] + s['deep'] - s['asleep']) > 2: bad.append(f'{k} sleep stages do not add up')
        if s and abs(s['asleep'] + s['awake'] - s['inBed']) > 2: bad.append(f'{k} asleep + awake is not in bed')
        if 'weight' in d and not 140 < d['weight'] < 180: bad.append(f"{k} weight {d['weight']}")
        for f in d.get('food', []):
            if not {'name', 'cal', 'pro'} <= f.keys(): bad.append(f'{k} incomplete food entry')
            elif f['pro'] * 4 > f['cal'] + 25: bad.append(f"{k} more protein than calories allow: {f['name']}")
    return bad

def main():
    a = argparse.ArgumentParser(); a.add_argument('cmd', choices='sleep food again close stats check'.split())
    a.add_argument('items', nargs='*'); a.add_argument('--weight', type=float); a.add_argument('--dry', action='store_true')
    now = datetime.now(ZoneInfo('America/New_York')); a.add_argument('--date', default=str(now.date()))
    o = a.parse_args(); D = load(); days = D['days']; k = o.date; save = o.cmd not in ('stats', 'check')
    if o.cmd == 'sleep':
        s, bed = parse_sleep(open(o.items[0], encoding='utf-8').read())
        d = days.setdefault(k, {}); d['sleep'] = s
        if o.weight: d['weight'] = o.weight
        if not d.get('food'): d['food'] = [dict(COFFEE)]; d['partial'] = True
        y = days.get(shift(k, -1), {})
        if len(y.get('food', [])) > 1: y.pop('partial', None)
        h = lambda m: f'{m//60}h{m%60:02d}'
        print(f"{k} asleep {h(s['asleep'])}, in bed {bed[1]}-{bed[2]}, deep {h(s['deep'])}, REM {h(s['rem'])}, core {h(s['light'])}, awake {h(s['awake'])}")
    elif o.cmd in ('food', 'again'):
        if k not in days: days[k] = {'food': [dict(COFFEE)], 'partial': True}
        L = days[k].setdefault('food', [])
        for it in o.items:
            if o.cmd == 'again':
                hit = next((f for x in sorted(days, reverse=True) for f in reversed(days[x].get('food', [])) if it.lower() in f['name'].lower()), None)
                if not hit: sys.exit(f'STOP: nothing logged matches "{it}"')
                e = dict(hit)
            else:
                p = [x.strip() for x in it.split('|')] + [''] * 3
                e = {'name': p[0], 'cal': int(p[1]), 'pro': int(p[2])}
                if p[5]: e['g'] = int(p[5])
                if p[3]: e.update(sodium=int(p[3]), sodEst=True)
                e['conf'] = p[4] or 'med'
            L.append(e); print(f"+ {e['name']}: {e['cal']} cal, {e['pro']} g")
    elif o.cmd == 'close': days[k].pop('partial', None)
    if k in days: print(f"{k}: {day_total(days[k],'cal')} cal, {day_total(days[k],'pro')} g protein, {day_total(days[k],'sodium')} mg sodium{' (open)' if days[k].get('partial') else ''}")
    if o.cmd in ('sleep', 'stats'): stats(D, k)
    bad = check(D)
    if bad: print('CHECK: ' + '; '.join(bad))
    elif o.cmd == 'check': print('check: ok')
    if save and not o.dry:
        D['days'] = dict(sorted(days.items())); D['updated'] = max(D['days'])
        D['stamp'] = f"{now:%b} {now.day}, {now.year}, {now.hour % 12 or 12}:{now:%M %p}"
        json.dump(D, open(P, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
main()
