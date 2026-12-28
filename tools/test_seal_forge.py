#!/usr/bin/env python3
# Copyright (c) 2026, The CAMO Project
# BSD-3-Clause, see LICENSE.
"""Offline tests for seal_forge.py. Run: python3 tools/test_seal_forge.py"""
import importlib.util
import json
import os
import sys

spec = importlib.util.spec_from_file_location('seal_forge', os.path.join(os.path.dirname(__file__), 'seal_forge.py'))
f = importlib.util.module_from_spec(spec)
spec.loader.exec_module(f)
failed = 0


def expect(name, ok, got=''):
    global failed
    print('%s: %s%s' % ('PASS' if ok else 'FAIL', name, '' if ok else ' (got %r)' % (got,)))
    failed += not ok


def pools(mine=600, kobold=100, rellik=40, tip=20000, mine_tip=None, broken=(), same=0):
    """Fake pool pages: how many of the last 1440 blocks each one found."""
    m = [tip - i * 2 for i in range(100)]
    k = [tip - 1 - i * 14 for i in range(kobold)][:102]
    if same:
        k = m[:same] + k
    r = [tip - 500 - i * 20 for i in range(rellik)]
    addr = 'C' + 'x' * 94

    def get(url):
        for b in broken:
            if b in url:
                raise OSError('down')
        if 'minebtq' in url:
            return {'network': {'height': (mine_tip or tip) + 1}, 'blocks_24h': mine,
                    'blocks': [{'height': h, 'orphan': False} for h in m]}
        if url.endswith('/blocks/day'):
            return {'blocks': [[0, h, 0] for h in k]}
        if 'kobold' in url:
            return {'height': tip + 1, 'miners': [{'addr': addr}]}
        if url.endswith('/stats'):
            return {'network_height': tip + 1}
        return {'blocks': [{'height': h, 'status': 'Mature', 'address': addr} for h in r] + [{'height': tip, 'status': 'Orphaned'}]}
    return get


def doc(**kw):
    return f.report(f.run(pools(**kw)), 1800000000)


def text(d):
    return json.dumps(d)


d = doc(mine=300)
expect('spread-out mining is OK', d['status'] == 'OK' and not d['problems'], d)
expect('three pools and the others are listed', len(d['checks']) == 4, d['checks'])
d = doc(mine=600)
expect('42% for one pool is WARN', d['status'] == 'WARN' and 'MineBTQ found 42% of the last 1440' in text(d), d)
d = doc(mine=720)
expect('50% for one pool is CRIT', d['status'] == 'CRIT' and 'more than half' in text(d), d)
expect('just under 40% is OK', doc(mine=575)['status'] == 'OK')
expect('a wild 24-hour count is capped at 100%', '100% of the last' in text(doc(mine=99999)))
d = doc(mine=300, broken=('kobold',))
expect('an unreadable pool is WARN, the others still count', d['status'] == 'WARN' and 'Kobold Pool: could not read' in text(d) and 'Rellik found' in text(d), d)
d = doc(broken=('minebtq', 'kobold', 'rellik'))
expect('no readable pool is WARN, never OK', d['status'] == 'WARN' and len(d['problems']) == 3, d)
d = doc(mine=300, mine_tip=19900)
expect('a stale pool page is WARN', d['status'] == 'WARN' and '100 blocks behind' in text(d), d)
d = doc(mine=300, same=10)
expect('two pools claiming the same blocks is WARN', 'claimed by two pools' in text(d), d)
expect('a few double claims are a normal race', 'claimed by two' not in text(doc(mine=300, same=2)))
expect('orphaned blocks do not count', f.read_rellik(pools())[1].isdisjoint({20000}))
expect('without a 24-hour count the block list is used', f.share(20000, set(range(19001, 20001, 2)), None, 1440) == (50.0, 1000))
expect('old blocks of a stopped pool count as 0%', f.share(20000, {100, 200}, None, 1440) == (0.0, 1440))
expect('a very short list is not judged', f.share(20000, {19990, 19995}, None, 1440)[0] is None)
expect('no miner address ends up in the report', 'xxxx' not in text(doc()))
print('ALL PASS' if not failed else '%d FAILED' % failed)
sys.exit(1 if failed else 0)
