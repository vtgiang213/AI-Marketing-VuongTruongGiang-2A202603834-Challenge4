"""Test kiểm video cuối bằng video tự vẽ và bộ chấm giả đọc màu. Không gọi mạng. Chỉ chứng minh logic, không chứng minh model thật nhìn đúng.
Trong video giả: ô xanh lá là chi tiết đúng, ô đỏ là chi tiết sai."""
import json, os, runpy, sys, tempfile, threading, cv2, numpy as np
import campaign as C, triage as T, judge as J, final_video as F, fix_request as Q
def no_net(*a, **k): raise AssertionError('test không được gọi mạng')
J.O.send = J.O.urllib.request.urlopen = no_net; TMP = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); D = TMP.name; J.O.LEDGER = D + '/so.json'; FPS = 15; W, H = 320, 176; G, R_ = (0, 220, 0), (0, 0, 230)
def video(name, shots, shift=0, extra=None):
    """shots: [(số frame, nền xám, màu ô hoặc None)]"""
    p = f'{D}/{name}.mp4'; v = cv2.VideoWriter(p, cv2.VideoWriter_fourcc(*'mp4v'), FPS, (W, H)); k = 0
    for n, bg, c in shots:
        for _ in range(n):
            f = np.full((H, W, 3), bg, np.uint8); f[20:60, 20:60] = np.array(c if c else (bg, bg, bg), np.uint8)
            if bg: f[80:90, (k * 7) % (W - 40):(k * 7) % (W - 40) + 40] = 255 if bg < 128 else 0  # có chuyển động
            if extra and extra[0] <= k < extra[1]: f[100:150, 200:260] = 255 - bg
            v.write(np.clip(f.astype(int) + shift, 0, 255).astype(np.uint8)); k += 1
    v.release(); return p
SH = [(60, 40, G), (50, 130, None), (1, 230, None), (60, 90, R_), (40, 180, None)]; FIXED = [(n, b, G if c == R_ else c) for n, b, c in SH]
BAD = video('goc', SH); LOG = []; LOCK = threading.Lock(); DOWN = set()
def seen(im): im = im.astype(int); r = (im[..., 2] > 150) & (im[..., 1] < 110) & (im[..., 0] < 110); g = (im[..., 1] > 150) & (im[..., 2] < 110) & (im[..., 0] < 110); return r.mean() > .001, g.mean() > .001
def fake(file, items, kind, scan=True, compare=None, fix=(), tag='', call=None, parents=(), must=None, aspect=None):
    k = tag.rsplit('_', 1)[-1]
    with LOCK: LOG.append((k, [x['id'] for x in items], bool(compare)))
    if k in DOWN: raise J.JudgeError('provider chậm')
    fr = [(0, J.load(file))] if kind == 'image' else J.frames(file, 8, (), 16); S = [(t, *seen(x)) for t, x in fr]; red = [t for t, r, _ in S if r]; st = 'fail' if red else 'pass' if any(g for *_, g in S) else 'na'; out = {}
    for x in items: s = ('fail' if red and k == 'x' and x['id'] == 'same_1' else 'pass') if x['id'].startswith('same_') else st; out[x['id']] = dict(id=x['id'], status=s, evidence='ô màu đỏ' if s == 'fail' else '', t=red[0] if s == 'fail' and kind != 'image' else None, box=None)
    return dict(results=out, found=[], side=None, doubt=[], timing=[dict(turn='1', queue=0, sec=1)])
REAL = J.check_full; IT = [dict(id='o', kind='text', question='Ô màu gì?', expected='Ô màu xanh lá')]
def go(*a, **k): J.check_full = fake; LOG.clear(); return F.check(*a, **k)

def test_chia_doan():
    v = dict(fps=10, n=400, shots=[(0, 50), (50, 70), (70, 75), (75, 275), (275, 400)]); P = F.split(v); assert P == [(0, 75), (75, 142), (142, 208), (208, 275), (275, 338), (338, 400)] and all(b - a <= 80 for a, b in P); assert P[0][0] == 0 and P[-1][1] == 400 and all(x[1] == y[0] for x, y in zip(P, P[1:]))
    assert F.split(dict(fps=30, n=60, shots=[(0, 60)])) == [(0, 60)]
def test_code_do():
    X, m, _ = F.technical(BAD, F.scan(BAD)); assert [(x['code'], x['span']) for x in X] == [('Q8', [7.33, 7.4])] and X[0]['ambiguous']
    X, *_ = F.technical(BAD, F.scan(BAD), dict(audio_required=True, duration=dict(value=10, hard=True)), '9:16'); assert {x['code'] for x in X if x.get('measured')} == {'Q9', 'BR5', 'CP3'}  # trái yêu cầu ghi rõ thì tự sửa
    p = video('den', [(45, 90, None), (15, 0, None), (45, 160, None), (6, 0, None)]); X, *_ = F.technical(p, F.scan(p)); assert [(x['code'], x['evidence']) for x in X if x['code'] == 'Q8'] == [('Q8', '15 frame đen ở giữa video')]  # đen ở cuối là bình thường
def test_tim_loi():
    r = go(BAD, IT); o = r['results']['o']; assert o['status'] == 'fail' and 7.4 <= o['t'] <= 11.5 and o['span'] == [7.4, 11.4] and sorted({k for k, *_ in LOG}) == ['1', '2', 'x']
    f = {x['code']: x for x in r['found']}; assert set(f) == {'BC6'} and [(d['code'], T.weigh(d)) for d in r['doubt']] == [('Q8', 'log')] and f['BC6']['ambiguous'] and f['BC6']['whole'] and r['measures']['duration_s'] == 14.1, r
    r = go(BAD, IT, parents=[dict(file='x', use='sản phẩm gốc')]); assert not next(x for x in r['found'] if x['code'] == 'BC6').get('ambiguous') and next(x for x in go(BAD, IT, parents=[dict(file='x', use='tem đúng')])['found'] if x['code'] == 'BC6')['ambiguous']  # có ảnh gốc thì biết bản nào đúng
def test_gop():
    r = lambda s, t=None: dict(status=s, evidence=s, t=t); m = lambda *S, **k: F.merge([dict(id='a', expected='x', **k)], {n: (n * 8., dict(a=r(*s) if isinstance(s, tuple) else r(s))) for n, s in enumerate(S)}, None)['a']
    assert m('na', 'pass', 'na')['status'] == 'pass' and m('pass', ('fail', 1.5))['t'] == 9.5 and m('pass', 'unsure')['status'] == 'unsure' and m('na', 'na')['status'] == 'na' and m('na', 'na', must=True)['status'] == 'fail' and F.merge([dict(id='a', expected='x')], {}, None)['a']['status'] == 'unsure'
def test_chua_chac_thi_chi_dung_cho():
    P = {0: (0., dict(a=dict(status='unsure', first='pass', evidence='p', t=1.))), 2: (11.5, dict(a=dict(status='unsure', first='fail', evidence='f', t=5.)))}; r = F.merge([dict(id='a', expected='x')], P, None)['a']; assert r['t'] == 16.5 and r['evidence'].startswith('f')
def test_mot_doan_khong_cham_duoc():
    DOWN.add('2')
    try: r = go(BAD, IT); assert r['results']['o']['status'] != 'fail' and [T.weigh(d) for d in r['doubt']] == ['hold', 'log'] and 'đoạn' in r['doubt'][0]['evidence']  # không giao như đã kiểm
    finally: DOWN.clear()
    a = r; r = go(BAD, IT, prior=a['results'], only=a['missing']); assert a['missing'] == ['1'] and [k for k, *_ in LOG] == ['2'] and r['results']['o']['status'] == 'fail' and not r['missing'], r  # chấm bù đúng phần thiếu
    DOWN.update('12x')
    try: go(BAD, IT); assert 0
    except J.JudgeError: pass
    finally: DOWN.clear()
def test_so_ban_sua():
    S = [(7.4, 11.4)]; ok = video('ok', FIXED); assert not F.compare(BAD, ok, S)[0]; assert 'Màu' in F.compare(BAD, video('mau', FIXED, 5), S)[0][0]; assert 'giây 1.33' in F.compare(BAD, video('them', FIXED, extra=(20, 30)), S)[0][0]
    assert 'Thời lượng' in F.compare(BAD, video('ngan', FIXED[:-1]), S)[0][0]; assert 'bị đổi' in F.compare(BAD, ok, [(0, 1)])[0][0] and not F.compare(BAD, ok)[0]
def test_chi_cham_lai_doan_da_sua():
    a = go(BAD, IT); r = go(video('ok', FIXED), IT, compare_to=BAD, scan_all=True, prior=a['results'], spans=[(7.4, 11.4)], again=['o']); assert r['judged'] == ['1'] and [k for k, *_ in LOG] == ['2'] and LOG[0][2] and r['results']['o']['status'] == 'pass' and not r['side']
    r = go(video('mau', FIXED, 5), IT, compare_to=BAD, prior=a['results'], spans=[(7.4, 11.4)], again=['o']); assert 'Màu' in r['side'] and len(r['judged']) == 2
def test_noi_dung_yeu_cau():
    t = Q.write([(dict(kind='text', question='Tem vàng ở đuôi xe ghi số gì?', expected='1555'), dict(evidence='chữ méo. Lần 1 ghi: abc', span=[16.27, 18.97])), (dict(expected='Có logo'), dict(evidence='thiếu logo', t=None))], ['tem đúng'], dict(duration_s=19.1, width=720, height=1078, has_audio=True))
    assert '16,27–18,97 giây: Tem vàng ở đuôi xe: chữ méo.' in t and 'Tem vàng ở đuôi xe đọc rõ đúng từng ký tự: "1555".' in t and 'Lần 1' not in t and 'Cả video: thiếu logo.' in t and 'image1 là tem đúng.' in t and 'âm thanh' in t; assert not [w for w in ('mask', 'tracking', 'ffmpeg', 'optical', 'composite', 'bước') if w in t.lower()]
def test_noi_voi_bo_cham_that():
    """Chạy judge.check_full thật với model giả, để chắc dữ liệu đi qua đúng dạng."""
    import test_judge as K; J.O.send = no_net; J.O.LEDGER = D + '/so.json'; J.check_full = REAL
    r = F.check(BAD, [K.it('a', 'color', 'Nền?', 'Nền xám')], call=lambda b: K.Fake(K.one(('a', 'pass', 'xám', K.BX), *[(f'same_{i}', 'pass', 'giống', K.BX) for i in range(3)]), choose=K.good)(b)); assert r['results']['a']['status'] == 'pass' and len(r['timing']) == 6 and not r['found'], r
def test_gui_frame_thay_video():
    os.environ['GUI_VIDEO'] = 'frame'
    try: c = J.body(BAD, 'video'); n = [x['type'] for x in c]; assert 'video_url' not in n and 8 <= n.count('image_url') <= 16 and c[1]['text'] == 'Giây 0.0:'
    finally: del os.environ['GUI_VIDEO']
    assert [x['type'] for x in J.body(BAD, 'video')] == ['video_url']
def test_doc_lai_chu():
    v = dict(fps=10, n=100, shots=[(0, 40), (40, 100)]); x = dict(id='a', expected='1555'); T_ = [k / 2 for k in range(20)]; s = lambda first, L: F.settle(x, dict(status='unsure', first=first, evidence='', t=1.), L, T_, v)
    z = s('fail', [(1., '1555', 'clear'), (4.5, 'TESS', 'broken'), (5., 'TAXS', 'clear'), (9., None, 'partial')]); assert z['status'] == 'fail' and z['span'] == [4., 10.] and z['t'] == 4.5 and '"TESS"' in z['evidence']  # đúng shot có chữ hỏng, không phải giây lượt 1 báo
    assert s('fail', [(4.5, 'X', 'broken'), (5., 'X', 'broken'), (7., '1555', 'clear')])['span'] == [4., 7.]
    assert s('pass', [(1., '1555', 'clear'), (2., '15', 'blurry')])['status'] == 'pass' and s('pass', [(1., 'X', 'broken'), (2., 'X', 'broken')])['status'] == 'unsure'  # chỉ một lượt thấy thì chưa đủ
    assert s('fail', [(1., '1555', 'clear')])['status'] == 'unsure' and s('fail', [(1., 'X', 'broken'), (2., '1555', 'clear')])['status'] == 'unsure' and s('fail', [(1., None, 'blurry')])['status'] == 'unsure' and s('unsure', [])['status'] == 'unsure'
def test_chi_dung_bang_chung_trong_doan():
    """Ca thật: tem trong đoạn vừa sửa đọc rõ 1555, lượt 1 chê tem ở một shot khác chưa sửa."""
    v = dict(fps=30, n=229, shots=[(0, 94), (94, 96), (96, 143), (143, 224), (224, 229)]); x = dict(id='a', expected='1555'); r = dict(status='unsure', first='fail', evidence='', t=3.13); L = [(3.13, None, 'blurry'), (4.87, '1555', 'clear'), (5.43, '1555', 'clear')]; Z = [[4.77, 7.47]]
    assert F.settle(x, r, L, [], v, Z)['status'] == 'pass' and F.settle(x, r, L, [], v)['status'] == 'unsure'
    assert F.settle(x, dict(r, t=5.), L, [], v, Z)['status'] == 'unsure' and F.settle(x, r, [(3.13, '1555', 'clear')], [], v, Z)['status'] == 'unsure'  # chê đúng trong đoạn, hoặc trong đoạn không đọc được gì: chưa đạt
def test_doc_lai_khong_lo_dap_an():
    seen_ = []; call = lambda b: seen_.append(b['messages'][0]['content']) or dict(choices=[dict(message=dict(content=json.dumps(dict(m1=[dict(t=0.1, text='X', state='broken'), dict(t='abc'), 'rác'])))) ], usage=dict(cost=.001))
    L, T_ = F.reread(BAD, [dict(id='a', question='Tem ghi 1555 phải không?', expected='1555')], 'v', call); t = ' '.join(x.get('text', '') for x in seen_[0]); assert '1555' not in t and L == dict(a=[(0., 'X', 'broken')]) and len(T_) == 16
def test_den_o_cuoi():
    J.check_full = lambda file, items, kind, *a, **k: dict(fake(file, items, kind, *a, **k), found=[dict(code='Q8', question='q', expected='e', evidence='đen', en=None, box=None, t=(3.3 if '2.mp4' not in file else 3.3))] if kind == 'video' else [])
    p = video('cuoi', [(60, 90, G), (45, 160, None), (3, 0, None)]); r = F.check(p, IT); assert not [x for x in r['found'] if x['code'] == 'Q8' and x['t'] > 6.8] and F.scan(p)['black'] == [[105, 108]]
def test_lech_giua_cac_shot_khong_truy_ve_cha():
    N = dict(g=dict(kind='asset', parents=[], cur=0, versions=[dict(results={}, made_from={})]), v=dict(kind='video', parents=['g'], cur=0, versions=[dict(results=dict(m=dict(status='fail'), k=dict(status='fail')), made_from=dict(g=0))]))
    s = dict(nodes=N, checklist=[dict(id='m', kind='look', whole=True), dict(id='k', kind='look')]); assert C.trace(s, 'v', 'm') == dict(origins=[('v', 0)], need=[], doubt=[], edges=[]) and C.trace(s, 'v', 'k')['need'] == [('g', 0)]
    s['checklist'][1]['code'] = 'Q7'; assert C.trace(s, 'v', 'k')['origins'] == [('v', 0)]; N['g']['ref'] = dict(file='a.mp4'); assert C.trace(s, 'v', 'k')['need'] == [('g', 0)]  # lỗi chuyển động: ảnh tĩnh không phải gốc, clip thì có thể
def test_user_chot_ban_dung():
    s = dict(nodes=dict(v=dict(cur=0, versions=[dict(results=dict(m=dict(status='fail', evidence='lệch', t=None)))])), checklist=[dict(id='m', kind='look', question='Theo bản nào?', expected='giống nhau', ambiguous=True)], log=[])
    C.answer(s, 'v', 'm', 'fail', 'Logo viết "Green SM"', '12.6-14.5', 'logo viết "GREEN SM"'); c = s['checklist'][0]; r = s['nodes']['v']['versions'][0]['results']['m']
    assert not c['ambiguous'] and 'Green SM' in c['question'] and 'bản nào' not in c['question'] and r['span'] == [12.6, 14.5] and T.route(c, r) == 'fix', (c, r)
    import fix_request; t = fix_request.write([(c, r)]); assert '12,6–14,5 giây: logo viết "GREEN SM".' in t and 'Cả video' not in t, t
def _one(doubt=(), **res):
    v = dict(ref=dict(id='x', file='bad.mp4'), checked=True, accepted=True, made_from={}, fix=[], results=res, doubt=list(doubt))
    return dict(nodes=dict(v=dict(id='v', kind='video', final=True, fix_cost=1, parents=[], cur=0, tries=0, versions=[v])), checklist=[dict(id='a', kind='text', question='Tem ghi gì?', expected='1555')], log=[], spent=0, renders=0, cost=dict(video=1), budget=99)
FLASH_ = dict(code='Q8', evidence='2 frame lạ', why='', t=3., span=[3., 3.07], minor=True, measured=True, question='frame lạ?', expected='không có frame lạ')
def test_loi_nho_di_kem():
    s = _one([dict(FLASH_)], a=dict(status='fail', evidence='sai', t=1., span=[1., 2.])); L = C.riders(s, 'v'); assert len(L) == 1 and C.riders(s, 'v') == L and len(s['checklist']) == 2  # gọi lại không thêm lần nữa
    assert C.fails(s, 'v') == ['a'], C.fails(s, 'v'); j = C._patch(s, 'v', '', ['a']); assert j['fix'] == ['a', *L] and '3–3,07 giây: 2 frame lạ.' in j['prompt'], j
    s['nodes']['v']['versions'][0]['results']['a']['status'] = 'pass'; assert not C.fails(s, 'v') and T.user_view(s, C)['ready'] == ['v'] and len(T.user_view(s, C)['noted']) == 1  # chỉ còn lỗi nhỏ thì không gửi sửa nữa
    s = _one([dict(FLASH_, answer='ổn')]); assert not C.riders(s, 'v')  # user đã nói không phải lỗi
def test_nho_loi_cu():
    import memory as M, shutil; d = D + '/nho'; os.makedirs(d); shutil.copy(BAD, d + '/bad.mp4'); W = dict(id='moi_1', only=['v'], kind='look', question='Bánh xe quay?', expected='Bánh xe quay', code='Q7'); ok = dict(status='pass', evidence='')
    s = _one(a=ok, moi_1=dict(status='fail', evidence='Đứng yên.', t=1., span=[1., 2.])); s['checklist'].append(dict(W)); M.learn(d, s)
    z = _one(a=ok); [k] = M.recall(d, z); r = z['nodes']['v']['versions'][0]['results'][k]; assert r['status'] == 'unsure' and r['span'] == [1., 2.] and T.route(C.item(z, k), r) == 'ask' and not M.recall(d, z)  # lần sau không thấy: hỏi, không im lặng
    M.learn(d, z); assert len(M.load(d)) == 1  # chưa xem lại thì chưa quên
    n = _one(); n['nodes']['v']['versions'][0].update(checked=False); n['nodes']['v']['cur'] = None; [k] = M.recall(d, n); assert k in [c['id'] for c in C.items(n, 'v')] and not n['nodes']['v']['versions'][0]['results']  # file chưa kiểm: thành mục phải chấm
    r.clear(); r.update(status='pass', evidence='quay đều'); M.learn(d, z); assert not M.load(d)  # xem lại và đạt thì mới bỏ
    e = '; '.join(x[3] for x in F.SAME); s = _one(m=dict(status='pass')); s['checklist'] += [dict(id='m', kind='look', question='', expected='')]; s['nodes']['v']['versions'][0]['results']['moi_2'] = dict(status='fail', evidence='lệch'); s['checklist'].append(dict(id='moi_2', only=['v'], kind='look', question='gộp', expected=e, whole=True, ambiguous=True)); M.learn(d, s); assert {q for q in next(iter(M.load(d).values()))} == {x[2] for x in F.SAME}
    shutil.copy(video('khac', FIXED, 5), d + '/bad.mp4'); assert not M.recall(d, _one(a=ok))  # file khác thì không áp
def test_nhan_tung_doan():
    """Agent sửa hai đoạn: một tốt, một sinh lỗi mới, lại lệch màu cả video. Chỉ đoạn tốt được nhận, phần còn lại giữ như bản gốc."""
    import graft as X; d = D + '/doan'; os.makedirs(d); P = lambda f: f'{d}/{f}'; import shutil
    shutil.copy(video('g2', [(60, 40, R_), (60, 130, None), (60, 90, R_)]), P('goc.mp4')); shutil.copy(video('s2', [(60, 40, G), (60, 130, None), (60, 90, G)], 6, (130, 170)), P('sua.mp4'))
    bad = lambda a, b: dict(status='fail', evidence=f'sai {a}', t=a, span=[a, b]); s = _one(a=bad(0., 4.), b=bad(8., 12.)); s['checklist'].append(dict(id='b', kind='look', question='Ô?', expected='xanh')); n = s['nodes']['v']; n['versions'][0]['ref'] = dict(file='goc.mp4')
    j = C.next_job(s); assert j['mode'] == 'patch' and j['fix'] == ['a', 'b']; Z = X.zones({c: n['versions'][0]['results'][c]['span'] for c in j['fix']}); assert [z['fix'] for z in Z] == [['a'], ['b']] and X.usable(P('goc.mp4'), P('sua.mp4'))
    C.received(s, j, dict(file='sua.mp4'), Z); assert s['spent'] == 1 and len(n['versions']) == 1
    def step(found, **res):
        g = C.next_job(s); assert g['mode'] == 'graft', g; out = f"g{len(n['versions'])}.mp4"; info = X.build(P(g['base']['file']), P(g['old']['file']), P(g['raw']['file']), [g['span']], g['skip'], P(out)); C.made(s, g, dict(file=out)); k = C.next_job(s); assert k['do'] == 'check' and k['scan']
        side, m = F.compare(P(g['base']['file']), P(out), [g['span']]); assert not side and m['drift'] < 1.2, (side, m); C.checked(s, k, {c: dict(status=res.get(c, 'pass')) for c in k['items']}, found); return info
    i = step([], a='pass', b='pass'); assert i['shift'] > 1 and i['after'] < .3, i  # lệch màu được chỉnh lại
    assert n['cur'] == 1 and n['versions'][1]['results']['b']['status'] == 'fail' and n['tries'] == 1  # b chưa được sửa ở bản này: bộ chấm nhìn nhầm cũng không làm lỗi biến mất
    step([dict(question='Có bóng đôi không?', expected='Không có bóng đôi', evidence='bóng đôi', code='Q4', t=9., span=[8., 12.])], a='pass', b='pass'); k = C.next_job(s); assert k['items'] == ['moi_1'] and not k['scan'] and k['version'] == 1  # lỗi mới: xem bản cũ có sẵn chưa
    C.checked(s, k, dict(moi_1=dict(status='pass'))); assert n['cur'] == 1 and n['versions'][2]['accepted'] is False and n['tries'] == 1 and 'queue' not in n and s['spent'] == 1
    j = C.next_job(s); assert j['mode'] == 'patch' and j['fix'] == ['b'] and 'bóng đôi' in j['prompt'] and 'LẦN SỬA TRƯỚC' in j['prompt'] and j['refs'][0]['ref']['file'] == 'g1.mp4', j  # lần hai chỉ còn đoạn hỏng
    at_ = lambda f, k: (lambda c: (c.set(1, k), c.read()[1])[1])(cv2.VideoCapture(P(f))); assert seen(at_('g1.mp4', 30)) == (False, True) and seen(at_('g1.mp4', 150)) == (True, False)
    C.received(s, j, dict(file='sua.mp4'), X.zones(dict(b=[8., 12.]))); step([], a='pass', b='fail'); assert n['tries'] == 2 and C.next_job(s)['do'] == 'ask_human' and n['cur'] == 1  # hết hai lần thì hỏi, vẫn giữ bản tốt
def test_ghep_giu_he_mau():
    """Video có khai hệ màu bt709: phần không sửa phải giữ nguyên màu sau khi ghép."""
    import graft as X, subprocess as P; src, new, out = f'{D}/hm.mp4', f'{D}/hm2.mp4', f'{D}/hm3.mp4'
    for p, c in ((src, 'orange'), (new, 'teal')): P.run([X.FF, '-y', '-v', 'error', '-f', 'lavfi', '-i', f'color={c}:s=320x176:r=15:d=2', '-pix_fmt', 'yuv420p', '-c:v', 'libx264', '-crf', '10', '-x264-params', 'colormatrix=bt709:colorprim=bt709:transfer=bt709', p], check=True)
    X.match, old = lambda *a: (None, 0., 0.), X.match
    try: X.build(src, src, new, [[1., 1.5]], [[1., 1.5]], out)
    finally: X.match = old
    side, m = F.compare(src, out, [[1., 1.5]]); assert not side and m['drift'] < 1, (side, m)
def test_loi_cu_ta_bang_loi_khac():
    """Đang xét đoạn 8–12 thì bộ chấm nhắc lại lỗi đã biết ở đoạn 0–4: không thành một lỗi hay câu hỏi mới."""
    bad = lambda a, b: dict(status='fail', evidence='đứng yên', t=a, span=[a, b]); s = _one(a=bad(0., 4.), b=bad(8., 12.)); s['checklist'][0]['code'] = 'Q7'; s['checklist'].append(dict(id='b', kind='look', question='Ô?', expected='xanh')); n = s['nodes']['v']
    n['versions'].append(dict(n['versions'][0], results={}, checked=False, accepted=None, fix=['b'], span=[8., 12.], batch=1, mode='graft', why='', doubt=[]))
    C.checked(s, dict(node='v', version=1, items=['a', 'b'], scan=True), dict(a=dict(status='pass'), b=dict(status='pass')), [dict(question='Xe chạy mượt?', expected='mượt', evidence='bị đứng', code='Q7', t=1., span=[0., 4.])]); assert n['cur'] == 1 and len(s['checklist']) == 2 and n['versions'][1]['results']['a']['status'] == 'fail'
def test_gop_doan():
    import graft as X; assert X.zones(dict(a=[12.6, 14.5], b=[12.9, 14.1], c=[14.63, 14.7], d=[16.27, 18.97])) == [dict(span=[12.6, 14.7], fix=['a', 'b', 'c']), dict(span=[16.27, 18.97], fix=['d'])] and X.zones(dict(a=None, b=[1, 2])) is None and X.zones({}) is None
def test_ca_vong_qua_run():
    """start -> tìm lỗi -> viết yêu cầu -> bản sửa bị cắt ngắn thì bỏ cả -> yêu cầu lần hai nói rõ chỗ chưa đạt -> bản lệch màu: chỉ lấy đoạn đã sửa, chỉnh màu rồi nhận."""
    import shutil, contextlib, io; J.check_full = fake; d = D + '/cd'; os.makedirs(d); [shutil.copy(p, d) for p in (BAD, video('mau', FIXED, 5), video('ngan', FIXED[:-1]))]
    json.dump(dict(name='t', budget=9999, cost=dict(image=1, video=4000, asset=0), checklist=[dict(IT[0], en='green')], nodes=[dict(id='phim', kind='video', final=True, fix_cost=1500, ref=dict(id='goc.mp4', file='goc.mp4'))]), open(d + '/chien_dich.json', 'w', encoding='utf-8'))
    import brief; old = brief.preflight_full; brief.preflight_full = lambda *a: dict(conflicts=[], warnings=[], must={}); here = os.path.dirname(os.path.abspath(__file__))
    def cmd(*a):
        b = io.StringIO(); sys.argv = ['run.py', d, *a]
        with contextlib.redirect_stdout(b):
            try: runpy.run_path(here + '/run.py', run_name='__main__')
            except SystemExit as e: print('THOÁT', e)
        return b.getvalue(), json.load(open(d + '/state.json', encoding='utf-8'))
    try:
        cmd('start'); o, s = cmd('auto'); assert (s.get('pending') or {}).get('node') == 'phim' and 'ô màu đỏ' in o and 'Ô màu xanh lá' in o and 'LẦN SỬA TRƯỚC' not in o, o
        cmd('made', 'phim_2', 'ngan.mp4'); o, s = cmd('auto'); assert s['nodes']['phim']['versions'][1]['accepted'] is False and 'LẦN SỬA TRƯỚC CHƯA ĐẠT' in o and 'Thời lượng đổi' in o, o
        o, s = cmd('made', 'phim_3', 'mau.mp4'); assert 'Nhận theo từng đoạn' in o and 'queue' in s['nodes']['phim']; o, s = cmd('auto'); n = s['nodes']['phim']; assert n['cur'] == 2 and n['versions'][2]['mode'] == 'graft' and not n['versions'][2]['side'] and 'queue' not in n and s['fix_spent'] == 3000 and '"do": "done"' in o, o  # frame lạ quá ngắn chỉ ghi nhật ký; ô khác nhau đã hết nhờ bản sửa
        q = T.user_view(s, C); assert q['ready'] == ['phim'] and not q['questions'] and q['noted'], q
    finally: brief.preflight_full = old
def test_doc_du_tieu_chi():
    c = F.coverage(IT, tech=dict(audio_required=True, duration=dict(value=15))); assert len(c) == 29 and all(not c[k].startswith('chưa') for k in ('BR3', 'BR5', 'BC5', 'Q9', 'CP3', 'CP5')) and c['BC7'].startswith('chưa kiểm') and F.coverage(IT)['BR5'].startswith('chưa kiểm')
if __name__ == '__main__':
    import traceback; bad = 0
    for k, f in list(globals().items()):
        if k.startswith('test_') and (len(sys.argv) < 2 or sys.argv[1] in k):
            try: f(); print('OK', k)
            except Exception: bad += 1; print('HỎNG', k); traceback.print_exc()
    sys.exit(bad)
