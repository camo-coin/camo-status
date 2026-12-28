#!/usr/bin/env python3
# Copyright (c) 2026, The CAMO Project
# BSD-3-Clause, see LICENSE.
"""Seal Forge: watches that mining stays spread out (hourly, GitHub Actions in camo-status).

CAMO blocks don't name their miner, so a pool's share can only come from the pool itself. Seal Forge reads the block
lists that the listed community pools publish and works out how many of the chain's last blocks (about one day) each
one found. Blocks are counted, not hashrate: a pool's hashrate figure is an estimate and can be far off.
WARN from 40% for one pool, CRIT from 50%. Report only: it changes nothing and contacts no pool. The rest of the
blocks (solo miners, P2Pool, pools that are not listed) is shown as "others". Miner addresses that a pool publishes
are not kept.

  python3 seal_forge.py --out forge.json
"""
import argparse
import json
import os
import time
import urllib.request

OK, WARN, CRIT = 0, 1, 2
LEVEL = {OK: 'OK', WARN: 'WARN', CRIT: 'CRIT'}
WARN_AT, CRIT_AT = 40.0, 50.0
DAY = 86400
MIN_SPAN = 100          # judge a pool only over at least this many chain blocks
UA = 'camo-seal-forge/1'


def fetch(url, limit=5_000_000):
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read(limit + 1)[:limit].decode())


# Each reader returns (chain tip the pool sees, {heights of its blocks}, blocks it says it found in 24 h or None).
def read_minebtq(get):
    d = get('https://camo.minebtq.com/data/pool.json')
    return (int(d['network']['height']) - 1, {int(b['height']) for b in d['blocks'] if not b.get('orphan')},
            int(d['blocks_24h']))


def read_kobold(get):
    s, d = get('https://koboldpool.com/api/camo/stats'), get('https://koboldpool.com/api/camo/blocks/day')
    return int(s['height']) - 1, {int(b[1]) for b in d['blocks']}, len(d['blocks'])


def read_rellik(get):
    s, d = get('https://camo.rellik.dev/api/camo/stats'), get('https://camo.rellik.dev/api/camo/blocks')
    return (int(s['network_height']) - 1,
            {int(b['height']) for b in d['blocks'] if str(b.get('status', '')).lower() != 'orphaned'}, None)


POOLS = {'MineBTQ': read_minebtq, 'Kobold Pool': read_kobold, 'Rellik': read_rellik}


def share(tip, heights, day_count, day_blocks):
    """(percent, chain blocks it was measured over) or (None, 0). The 24-hour count wins when the pool gives one."""
    if day_count is not None and day_blocks:
        return min(100.0, 100.0 * day_count / day_blocks), day_blocks
    heights = {h for h in heights if tip - day_blocks < h <= tip}
    if not heights:
        return 0.0, day_blocks
    span = tip - min(heights) + 1
    if span < MIN_SPAN:
        return None, 0
    return 100.0 * len(heights) / span, span


def verdict(name, pct, span):
    if pct is None:
        return OK, '%s: too few blocks to judge' % name
    text = '%s found %.0f%% of the last %d blocks' % (name, pct, span)
    if pct >= CRIT_AT:
        return CRIT, text + ': more than half, so it could reverse payments. Ask miners to move, wait for more confirmations'
    if pct >= WARN_AT:
        return WARN, text + ': getting too big, ask miners to spread out'
    return OK, text


def run(get=fetch, day_blocks=DAY // 60):
    checks, seen, total = [], {}, 0.0

    def add(level, check, msg):
        checks.append({'level': LEVEL[level], 'check': check, 'message': msg})
    data = {}
    for name, reader in POOLS.items():
        try:
            data[name] = reader(get)
        except Exception as e:  # noqa: BLE001 (any failure to read is the finding)
            add(WARN, 'unreadable', '%s: could not read its block list (%s)' % (name, type(e).__name__))
    top = max((d[0] for d in data.values()), default=0)
    for name, (tip, heights, count) in data.items():
        if top - tip > 30:
            add(WARN, 'behind', '%s: its page is %d blocks behind the others' % (name, top - tip))
        pct, span = share(tip, heights, count, day_blocks)
        lvl, msg = verdict(name, pct, span)
        add(lvl, 'share', msg)
        total += pct or 0
        for h in heights:
            seen.setdefault(h, []).append(name)
    twice = {h: n for h, n in seen.items() if len(n) > 1}
    if len(twice) > 3:   # a few can be blocks that lost a race
        add(WARN, 'claims', '%d blocks are claimed by two pools (first: %d, %s)' % (
            len(twice), min(twice), ' and '.join(twice[min(twice)])))
    if data:
        add(OK, 'others', 'solo miners, P2Pool and other pools: about %.0f%%' % max(0.0, 100 - total))
    return checks


def report(checks, now):
    worst = max((k for k, v in LEVEL.items() for c in checks if c['level'] == v), default=OK)
    return {'feed': 'camo-seal-forge/1', 'status': LEVEL[worst], 'updated': int(now),
            'updated_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now)),
            'problems': [c for c in checks if c['level'] != 'OK'], 'checks': checks}


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    p.add_argument('--out', required=True, help='report file (JSON)')
    a = p.parse_args()
    doc = report(run(), time.time())
    with open(a.out + '.tmp', 'w') as f:
        json.dump(doc, f, indent=1)
        f.write('\n')
    os.replace(a.out + '.tmp', a.out)
    print('Seal Forge: %s' % doc['status'])
    for c in doc['checks']:
        print('  %-4s %-10s %s' % (c['level'], c['check'], c['message']))


if __name__ == '__main__':
    main()
