"""Test chạy cùng lúc: đồng hồ giả lập cho phần lớn, luồng thật cho một test. Không gọi mạng."""
import json, random, time
import campaign as C, flow, triage as T, test_campaign as X
from simulate_timing import Virtual
ok = lambda j, st='pass', **k: dict(dict(results={c: dict(status=st, evidence='') for c in j['items']}, found=[], side=None, doubt=[]), **k)
def spec(n=4, root=False): return dict(name='v', checklist=[dict(id='chu', kind='text', question='q', expected='x')], nodes=([dict(id='goc', kind='image', prompt='G')] if root else []) + [dict(id=f'c{k}', kind='video', prompt=f'P{k}', parents=['goc'] if root else []) for k in range(n)])
new = lambda n=4, root=False, b=999, **k: C.new(dict(spec(n, root), **k), b, dict(image=1, video=4, asset=0))
mk = lambda took=180: lambda s, j: lambda: dict(ref=j['node'], took=took)

def test_kiem_ngay_khi_clip_xong():
    E = Virtual(1, 4); s = new(); saw = []; e = flow.run(s, mk(), lambda s, j: (saw.append((j['node'], E.now())), lambda: ok(j, took=40))[1], engine=E)
    assert e['do'] == 'done' and saw == [('c0', 180), ('c1', 360), ('c2', 540), ('c3', 720)] and s['runs'][0]['extra'] == 40 and s['runs'][0]['making'] == 720
def test_goc_dat_moi_tao_con():
    E = Virtual(); s = new(3, True); at = {}; flow.run(s, lambda s, j: (at.setdefault(j['node'], E.now()), lambda: dict(ref='x', took=30))[1], lambda s, j: lambda: ok(j, took=40), engine=E); assert at == dict(goc=0, c0=70, c1=70, c2=70)
def test_cham_qua_thi_bao_chua_kiem():
    E = Virtual(); s = new(); told = []; seen = []
    def late(L): told.append((L, E.now())); seen.append(T.user_view(s, C))
    e = flow.run(s, mk(), lambda s, j: lambda: ok(j, took=900 if j['node'] == 'c2' else 40), late=late, engine=E)
    assert told == [(['c2'], 310)] and e['do'] == 'unfinished' and seen[0]['ready'] == ['c0', 'c1', 'c3'] and seen[0]['not_ready'] == [dict(file='c2', wrong=[], unchecked=True)]
    assert s['nodes']['c2']['versions'][0]['checked'] and T.user_view(s, C)['ready'] == ['c0', 'c1', 'c2', 'c3'] and flow.run(s, None, None, engine=Virtual())['do'] == 'done'  # kết quả về muộn vẫn được giữ
def test_dang_tao_thi_khong_tinh_la_cham():
    s = new(2); told = []; e = flow.run(s, lambda s, j: lambda: dict(ref='x', took=10 if j['node'] == 'c0' else 800), lambda s, j: lambda: ok(j, took=300 if j['node'] == 'c0' else 20), late=told.append, engine=Virtual()); assert e['do'] == 'done' and not told
def test_hong_mot_file_khong_dung_ca_bo():
    def check(s, j):
        if j['node'] == 'c1': raise RuntimeError('file hỏng')
        return lambda: ok(j) if j['node'] != 'c2' else dict(error='provider lỗi')
    s = new(); e = flow.run(s, mk(), check, engine=Virtual()); v = T.user_view(s, C); assert set(e['broken']) == {'c1', 'c2'} and v['ready'] == ['c0', 'c3'] and all(x['unchecked'] for x in v['not_ready'])
    s = json.loads(json.dumps(s)); assert 'flying' not in s and flow.run(s, None, lambda s, j: lambda: ok(j), engine=Virtual())['do'] == 'done' and len(T.user_view(s, C)['ready']) == 4  # chạy lại là đi tiếp
def test_khong_vuot_tien_khi_nhieu_viec_cung_luc():
    s = new(4, b=9); e = flow.run(s, mk(), lambda s, j: lambda: ok(j), engine=Virtual()); assert e['do'] == 'stop' and s['spent'] == 8
    s = new(4, fix_ratio=.5); e = flow.run(s, mk(), lambda s, j: lambda: ok(j, 'fail'), engine=Virtual()); assert s['fix_spent'] <= 8 and e['do'] == 'ask_human'
def test_nho_dung_cha_luc_bat_dau():
    s = new(1, True); s['nodes']['goc']['versions'].append(C._ver(s, 'goc', 'g', '')); C.checked(s, C.next_job(s), dict(chu=dict(status='pass'))); j = dict(C.next_job(s), made_from=dict(goc=0)); s['nodes']['goc']['cur'] = 7; C.made(s, j, 'r'); assert s['nodes']['c0']['versions'][0]['made_from'] == dict(goc=0)
def test_luong_that():
    s = new(); t = time.time(); e = flow.run(s, lambda s, j: lambda: (time.sleep(.2 * (1 + int(j['node'][1]))), dict(ref='x'))[1], lambda s, j: lambda: (time.sleep(.2), ok(j))[1]); assert e['do'] == 'done' and .9 < time.time() - t < 1.6, time.time() - t
    s = new(2); told = []; e = flow.run(s, lambda s, j: lambda: dict(ref='x'), lambda s, j: lambda: (time.sleep(1 if j['node'] == 'c1' else .05), ok(j))[1], late=lambda L: told.append((L, time.time())), patience=.3); assert told[0][0] == ['c1'] and time.time() - told[0][1] > .4 and e['do'] == 'unfinished'

def world(R):
    """Một chiến dịch ngẫu nhiên với bộ tạo, bộ chấm giả của test_campaign. Trả về hàm dựng lại y hệt để so hai cách chạy."""
    I = X.IT; goc = {x for x in I if R.random() < .25}; born = {i: {x for x in I if R.random() < .15} for i in ['goc', 'nv', *X.KIDS]}; stub = {(i, x) for i in born for x in I if R.random() < .1}; two = R.random() < .5; b = R.choice([12, 25, 999]); f = None if R.random() < .5 else dict(X.full(goc), nv=[]) if two else X.full(goc); seed = R.random()
    def go(engine):
        s = X.S(f, b, two); Q = random.Random(seed); most = []
        def make(s, j):
            r = set().union(*(X.U(x['ref']) for x in j['refs']), born.get(j['node'], ()) if j['why'] == 'tạo mới' else ()) - {c for c in j['fix'] if (j['node'], c) not in stub}; r |= {c for c in j['fix'] if (j['node'], c) in stub}
            most.append(s['spent'] + C.held(s, 'cost')); assert not C.dirty(s, j['node']) and not C.up_busy(s, j['node']); return lambda: dict(ref=X.J(r), took=Q.randint(1, 300))
        check = lambda s, j: lambda: dict(results={c: dict(status='fail' if c in X.U(j['ref']) else 'pass', evidence='') for c in j['items']}, found=[], side=None, doubt=[], took=Q.randint(1, 80))
        e = flow.run(s, make, check, engine=engine); assert max(most, default=0) <= b and s['spent'] <= b; return s, e
    return go
def test_ngau_nhien():
    R = random.Random(7); a = c = same = done = 0; t1 = t4 = 0
    for _ in range(1500):
        go = world(R); s1, e1 = go(Virtual(1, 1)); s4, e4 = go(Virtual(4, 4)); a += s1['renders']; c += s4['renders']; t1 += s1['runs'][0]['total']; t4 += s4['runs'][0]['total']
        assert e4['do'] in ('done', 'ask_human', 'stop'), e4
        if e4['do'] == 'done': assert X.clean(s4); done += 1
        if 'stop' not in (e1['do'], e4['do']): assert e1['do'] == e4['do'] and [bool(C.fails(s1, i)) for i in s1['nodes']] == [bool(C.fails(s4, i)) for i in s4['nodes']]; same += 1
        for i, n in s4['nodes'].items():
            for v in n['versions']: assert all(s4['nodes'][p]['versions'][k]['accepted'] is not False for p, k in v['made_from'].items())
    print(f'   {done} bộ xong hẳn, {same} bộ so được với chạy lần lượt; số lần tạo {a} -> {c}, tổng giây {t1:.0f} -> {t4:.0f}')
if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'): f(); print('OK', k)
