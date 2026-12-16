"""Verify the recorded results or a rerun directory against the reviewed snapshot."""
import json, sys
from pathlib import Path
import struct

if not __debug__:
    sys.exit("Run Python with assertions enabled to verify the evidence.")

root = Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).parent/'results'
def load(name):
    return json.loads((root/(name+'.json')).read_text())
def f32(z):
    return struct.unpack('<f',struct.pack('<f',z))[0]
a,b=load('depth-1'),load('depth-8')
assert a['workers']==1 and b['workers']==8 and a['cases']==b['cases']
assert a['reduction']=={'sequences':59049,'wrong':0}
def winner(row):return row['reference']['fast']['winner']
rows=a['cases']
assert len(rows)==12
for row in rows:
    assert row['reference']['high']['winner']==winner(row)==row['rankedWinner']==row['preview']['winner']
for backend in ['native','numpy']:
    wrong=sum(row[backend]['winner']!=winner(row) for row in rows)
    assert wrong==6
    print(backend,'shaded winner differences',wrong,'of 12')
# Hypothetical static cache. The first object is dynamic, the second is static.
# Restore the second object's stored depth and replay the earlier object.
row=next(r for r in rows if r['order']==['red','green'] and r['positions']==[1e-9,2e-9])
dynamic,static=[1/(4-z) for z in row['positions']]
restored=f32(static)
naive='red' if dynamic>restored or f32(dynamic)==restored else 'green'
assert winner(row)=='green' and naive=='red'
print('Counterexample, upstream / proposed shortcut',winner(row),naive)
c=load('compare')
for key in ('clean','rgba','depth'):assert c[key]['exit']==0
assert '0 RGB mismatches, 0 depth mismatches' in c['clean']['lines'][-1]
assert 'View 7: 1 RGB differences, 0 depth differences' in c['rgba']['lines'][0]
assert 'View 7: 0 RGB differences, 1 depth differences' in c['depth']['lines'][0]
assert [c[key]['expectedP95ms'] for key in ('4','36','120')]==[16,139,462]
assert 'IndexError' in c['4']['reported']
assert '139.00 ms p95' in c['36']['reported']
assert '223.00 ms p95' in c['120']['reported'] and c['120']['expectedP95ms']==462
s=load('bounds')
assert set(s) == set(("castle chess city desk engine fair garage garden lighthouse neon "
                      "phone plush seagrass showcase station watch").split())
print('16x16 mask comparison')
for k,v in s.items():
    assert set(v['regions']) == {'8x8', '16x16', '32x32', '32x4', '960x1'}
    for g in v['regions'].values():
        assert g['missedPixelFrames']==0 and 0 <= g['actualPct'] <= g['predictedPct'] <= 100
    g=v['regions']['16x16']
    print(k,g['actualCount'],g['predictedCount'],g['missedWhenMotionOnly'])
assert {name for name,r in s.items() if r['framesWithFallback']}=={'neon','seagrass','plush'}
assert sum(r['regions']['16x16']['missedWhenMotionOnly'] for r in s.values())==1497704
png=load('png')
for mode in ('preview','shaded'):
    assert set(png[mode]) == {'pillow_default', 'pillow_1', 'filter0_1', 'sub_1'}
    for d in png[mode].values():
        assert d['n']==72 and d['median_ms']>0 and d['median_bytes']>0
# The saved repeat used the same host and dependencies. New runs may differ.
if len(sys.argv)==1:
    repeat=load('png-rerun')
    for mode in ('preview','shaded'):
        assert set(repeat[mode]) == set(png[mode])
        for method,d in repeat[mode].items():
            assert d['n']==72 and d['median_ms']>0
            assert d['median_bytes']==png[mode][method]['median_bytes']
h=load('runs')
assert abs(h['medianOfViewMeans']-7.8642908281)<1e-6
assert h['totalRuns']==1217633
print('Evidence checks passed. The recorded defects are expected on 391c296.')
