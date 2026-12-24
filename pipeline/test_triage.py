"""Luật tự sửa hay hỏi, chỉ dùng dữ liệu giả."""
import campaign as C, triage as T
r = lambda st, **k: dict(status=st, evidence='e', **k)
c = lambda i='a', **k: dict(dict(id=i, kind='look', question='q?', expected='x'), **k)
def test_luat():
    for k in ('text', 'count', 'color', 'look', 'action'): assert T.route(c(kind=k), r('fail')) == 'fix', k       # brief ghi rõ, hai lượt cùng thấy
    assert T.route(c(ambiguous=True), r('fail')) == 'ask' and T.route(c(code='Q4-1'), r('fail')) == 'ask'         # hai nghĩa, hoặc có thể cố ý
    for k in ('BC7-1', 'CP1-1', 'CP2-1'): assert T.route(c(code=k), r('fail')) == 'ask', k
    assert T.route(c('moi_1', code='Q1-1'), r('fail')) == 'fix' and T.route(c('moi_1', code='BC5-1'), r('fail')) == 'ask'  # claim lạ: không biết số đúng
    assert T.route(c(code='BC5-1', kind='text'), r('fail')) == 'fix' and T.route(c(kind='text'), r('unsure')) == 'ask'
    assert T.route(c(minor=True), r('unsure')) == 'log' and T.route(c(minor=True, kind='text'), r('unsure')) == 'ask'  # chữ không bao giờ là chuyện nhỏ
    assert T.route(c(code='CP1-1'), r('fail', by='người')) == 'fix' and T.route(c(), r('pass')) is None
def test_khong_bo_qua_loi_nang():
    for k in ('Q1-1', 'Q5-4', 'BC2-1', 'BC6-2'): assert T.route(c(code=k, minor=True), r('unsure')) == 'ask', k
    x = c('moi_1', code='Q4-2'); assert T.route(x, r('fail')) == 'ask' and T.below(x, r('fail')) and not T.below(c('moi_1', code='Q4-1'), r('fail'))  # chữ chìm: không giao; chữ hiện hơi ngắn: vẫn giao, kèm câu hỏi
def make(ratio=None, look=True, kinds=('image',)):
    return C.new(dict(name='t', second_look=look, fix_ratio=ratio, generator=dict(kinds=list(kinds)), checklist=[c('chu', kind='text', expected='12:30', en='12:30'), c('mau', kind='color'), c('nen', minor=True)],
        nodes=[dict(id='goc', kind='image', prompt='P', ref='g'), dict(id='con', kind='image', parents=['goc'], prompt='P', ref='c'), dict(id='v', kind='video', parents=['goc'], prompt='P', ref='v')]), 99, dict(image=1, video=1, asset=0))
def grade(s, **bad):
    for j in list(C.new_files(s)): C.checked(s, j, {x: r(bad.get(j['node'], {}).get(x, 'pass')) for x in j['items']})
def test_xem_them_truoc_khi_hoi():
    s = make(); grade(s, con=dict(mau='unsure', nen='unsure')); j = C.next_job(s); assert (j['do'], j['node'], j['items']) == ('look', 'con', ['mau'])
    C.looked(s, j, dict(mau='pass')); assert C.next_job(s)['do'] == 'done'                                         # tự gỡ được thì user không thấy gì
    s = make(); grade(s, con=dict(mau='unsure')); C.looked(s, C.next_job(s), {}); j = C.next_job(s); assert j['do'] == 'ask_human' and len(j['questions']) == 1
    s = make(); grade(s, con=dict(mau='unsure')); C.looked(s, C.next_job(s), dict(mau='fail')); assert C.next_job(s)['do'] == 'generate'
D = lambda code, **k: dict(dict(code=code, evidence=f'thấy {code}', why='w'), **k)
def test_nghi_van_khong_bi_nuot():
    assert [T.weigh(D(k)) for k in ('CP1', 'CP2-1', 'CP3-1', 'BC6', 'BC2', 'Q4-2', None)] == ['hold'] * 7 and [T.weigh(D(k)) for k in ('Q1', 'Q5-4', 'side', 'Q2', 'Q8')] == ['ask', 'ask', 'ask', 'log', 'log']
    for code in ('CP1', 'CP3-1', None):
        s = make(look=False); J = list(C.new_files(s)); [C.checked(s, j, {x: r('pass') for x in j['items']}, doubt=[D(code)] if j['node'] == 'con' else []) for j in J]
        j = C.next_job(s); u = T.user_view(s, C); assert j['do'] == 'ask_human' and u['ready'] == ['goc', 'v'] and u['not_ready'][0]['check'] == [f'thấy {code}'], code
        C.answer_doubt(s, 'con', j['questions'][0]['doubt'], False); assert C.next_job(s)['do'] == 'done' and len(T.user_view(s, C)['ready']) == 3   # user nói ổn thì giao
    s = make(look=False); [C.checked(s, j, {x: r('pass') for x in j['items']}, doubt=[D('Q1'), D('Q2')] if j['node'] == 'con' else []) for j in list(C.new_files(s))]; u = T.user_view(s, C)
    assert len(u['ready']) == 3 and len(u['questions']) == 1 and [x['code'] for x in u['noted']] == ['Q2']; C.answer_doubt(s, 'con', 0, True); j = C.next_job(s); assert (j['do'], j['node']) == ('check', 'goc'); C.checked(s, j, {x: r('pass') for x in j['items']}); j = C.next_job(s); assert (j['do'], j['node']) == ('generate', 'con')  # user xác nhận thì sửa
def test_nghi_van_khi_sua():
    s = make(look=False); s['nodes']['goc']['versions'][0]['doubt'] = [D('CP1')]; grade(s, con=dict(chu='fail')); assert C.next_job(s)['do'] == 'ask_human'                       # ảnh gốc đang bị nghi: chưa làm file con
    s = make(look=False); grade(s, con=dict(chu='fail')); j = C.next_job(s); C.made(s, j, 'c2'); j = C.next_job(s); C.checked(s, j, {x: r('pass') for x in j['items']}, doubt=[D('CP1')]); assert s['nodes']['con']['cur'] == 0  # bản sửa có nghi vấn nặng: không nhận
    s = make(look=False); [C.checked(s, j, {x: r('fail' if j['node'] == 'con' and x == 'chu' else 'pass') for x in j['items']}, doubt=[D('CP3-1')] if j['node'] == 'con' else []) for j in list(C.new_files(s))]
    j = C.next_job(s); C.made(s, j, 'c2'); j = C.next_job(s); C.checked(s, j, {x: r('pass') for x in j['items']}, doubt=[D('CP3-1')]); assert s['nodes']['con']['cur'] == 1 and 'con' not in T.user_view(s, C)['ready']  # nghi vấn có từ trước thì vẫn nhận phần đã sửa, nhưng chưa giao
def test_file_phai_lam_lai_thi_chua_hoi():
    s = make(); grade(s, v=dict(chu='fail', mau='unsure')); j = C.next_job(s); u = T.user_view(s, C)
    assert j['do'] == 'ask_human' and u['ready'] == ['goc', 'con'] and [x['file'] for x in u['not_ready']] == ['v'] and not u['questions']
def test_muc_san():
    ok = lambda x, st, **k: not T.below(x, r(st, **k))
    assert not ok(c(kind='text'), 'fail') and not ok(c(kind='text'), 'unsure') and not ok(c('moi_1', code='Q1-1'), 'fail') and not ok(c(code='CP2-1'), 'fail')
    assert ok(c(code='Q4-1'), 'fail') and ok(c(ambiguous=True), 'fail') and ok(c(minor=True), 'fail') and ok(c(), 'pass')
    s = make(); s['checklist'].append(c('hien', code='Q4-1')); grade(s, con=dict(hien='fail')); u = T.user_view(s, C); assert 'con' in u['ready'] and len(u['questions']) == 1  # chữ hiện ngắn: vẫn giao, kèm một câu hỏi
PRICE = dict(image=600, video=1400, asset=0)
def bo(nodes, bad, cost=PRICE):
    s = C.new(dict(name='t', fix_ratio=1, checklist=[c('chu', kind='text', expected='12:30', en='12:30'), c('mau', kind='color')], nodes=[dict(id=i, kind=k, parents=p, prompt='P', ref=i) for i, k, p in nodes]), 1e9, cost); grade(s, **bad); return s
def chay(s, bad=None):
    """Sửa tới khi hệ thống dừng. bad: {file: số lần sửa hỏng}."""
    bad = dict(bad or {}); G = []
    while (j := C.next_job(s))['do'] in ('generate', 'check'):
        if j['do'] == 'generate': C.made(s, j, 'n'); G.append(j['node']); continue
        hong = bad.get(j['node'], 0) > 0 and j.get('compare'); bad[j['node']] = bad.get(j['node'], 0) - bool(hong); C.checked(s, j, {x: r('fail' if hong and x in j['fix'] else 'pass') for x in j['items']})
    return j, G
FIVE = [('goc', 'image', []), *[(x, 'image', ['goc']) for x in 'abd'], ('v', 'video', ['goc'])]; ALL = {x: dict(chu='fail') for x in ('goc', 'a', 'b', 'd', 'v')}
def test_muc_chi():
    for nodes, bad, want in (([('a', 'image', [])], dict(a=dict(chu='fail')), 600), ([('goc', 'image', []), ('v', 'video', ['goc'])], dict(v=dict(chu='fail')), 1400), (FIVE, dict(goc=dict(chu='fail')), 600), (FIVE, ALL, 3800)):
        s = bo(nodes, bad); j, G = chay(s); assert j['do'] == 'done' and s['fix_spent'] == want <= C.allowance(s) and not T.user_view(s, C)['not_ready']  # cả bốn ca đều sửa hết, không hỏi
def test_het_tien_thi_loi_nang_truoc():
    s = bo([(x, 'image', []) for x in 'abde'], dict(a=dict(mau='fail'), b=dict(mau='fail'), d=dict(chu='fail'), e=dict(chu='fail'))); s['fix_ratio'] = .5; j, G = chay(s)
    assert G == ['d', 'e'] and s['fix_spent'] == 1200 and [x['file'] for x in T.user_view(s, C)['not_ready']] == ['a', 'b']
def test_sua_hong_khong_giao():
    s = bo([('a', 'image', [])], dict(a=dict(chu='fail'))); j, G = chay(s, dict(a=1)); assert G == ['a'] and T.user_view(s, C)['ready'] == []       # hết mức chi, không giao bản lỗi
    s = bo([(x, 'image', []) for x in 'ab'], dict(a=dict(chu='fail'))); j, G = chay(s, dict(a=2)); u = T.user_view(s, C); assert G == ['a', 'a'] and u['ready'] == ['b'] and u['not_ready'][0]['wrong'] == ['12:30']
def test_ngau_nhien():
    import random
    for k in range(1500):
        random.seed(k); s = bo(FIVE, {x: {y: 'fail' for y in ('chu', 'mau') if random.random() < .4} for x in ALL}, dict(image=random.choice([150, 600, 1740]), video=random.choice([600, 1400, 10000]), asset=0))
        j, G = chay(s, {x: random.randint(0, 2) for x in ALL}); u = T.user_view(s, C)
        assert s['fix_spent'] <= C.allowance(s) and j['do'] in ('done', 'ask_human') and all(not C.fails(s, i) for i in u['ready']) and (j['do'] == 'done') <= (not u['not_ready']), k
if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_'): f(); print('OK', k)
