"""Test bộ chấm và bộ đọc brief bằng model giả: không gọi mạng, không tốn tiền. Chỉ chứng minh logic, không chứng minh model thật nhìn đúng.
python -X utf8 test_judge.py"""
import json, os, re, sys, tempfile, time, cv2, numpy as np
import judge as J, brief as B
TMP = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); D = TMP.name; J.O.LEDGER = D + '/so.json'; J.O.MAX_USD = 50; J.O.time = type('t', (), dict(sleep=staticmethod(lambda s: None), time=staticmethod(time.time)))
def no_net(*a, **k): raise AssertionError('test không được gọi mạng')
J.O.send = J.O.urllib.request.urlopen = no_net

# ---------- file giả ----------
def img(name, w=320, h=240):
    im = np.full((h, w, 3), 200, np.uint8); cv2.rectangle(im, (w // 3, h // 3), (w // 2, h // 2), (40, 90, 160), -1); open(f'{D}/{name}', 'wb').write(cv2.imencode('.' + name.rsplit('.', 1)[1], im)[1].tobytes()); return f'{D}/{name}'
def clip(name, n=60, flash=None, w=320, h=180):
    v = cv2.VideoWriter(f'{D}/{name}', cv2.VideoWriter_fourcc(*'mp4v'), 30, (w, h))
    for i in range(n): f = np.full((h, w, 3), 255 if flash and flash[0] <= i < flash[1] else 60, np.uint8); cv2.circle(f, (40 + i, 90), 20, (0, 0, 200), -1); v.write(f)
    v.release(); return f'{D}/{name}'
A, V, A2, V2 = img('anh.png'), clip('phim.mp4'), img('cu.png'), clip('phim_cu.mp4')

class Fake:
    """one: câu trả lời lần 1. read: {đoạn trong câu hỏi: chữ đọc được}. choose: hàm (câu a, câu b) -> câu được chọn, hoặc giá trị trả thẳng."""
    def __init__(s, one, read={}, choose=None, two=None): s.one, s.read, s.choose, s.two, s.log = one, read, choose, two, []
    def __call__(s, body):
        c = body['messages'][0]['content']; t = '\n'.join(x['text'] for x in c if x['type'] == 'text'); s.log.append(c)
        if 'Trả lời từng mục, chỉ dựa vào' not in t: r = s.one(len(s.log)) if callable(s.one) else s.one
        elif s.two is not None: r = s.two
        else:
            r = dict(read={}, choose={}); s.t2 = t
            for m, q in re.findall(r'^- (m\d+): (?!a\) )(.*)$', t, re.M): r['read'][m] = next((v for k, v in s.read.items() if k in q), None)
            for m, a, b in re.findall(r'^- (m\d+): a\) (.*?)  b\) (.*)$', t, re.M): x = s.choose(a, b) if s.choose else None; r['choose'][m] = 'a' if x == a else 'b' if x == b else x
        if isinstance(r, Exception): raise r
        return r if isinstance(r, dict) and ('error' in r or 'choices' in r) else dict(choices=[dict(message=dict(content=r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)))], usage=dict(cost=.001))
    def images(s, k): return sum(x['type'] != 'text' for x in s.log[k])
def it(i, kind, q, e, **k): return dict(id=i, kind=kind, question=q, expected=e, **k)
def one(*r, other=(), side=None): return dict(results=[dict(zip(('id', 'status', 'seen', 'box'), x)) for x in r], other=list(other), side=side)
good = lambda a, b: a if b.startswith('Không') else b if a.startswith('Không') else a  # chọn câu khẳng định
bad = lambda a, b: b if good(a, b) == a else a
def pick(s): return lambda a, b: a if s in a else b if s in b else None
def st(x): return {i: r['status'] for i, r in (x['results'] if isinstance(x, dict) else x[0]).items()}
def run(file, items, f, **k): return J.check_full(file, items, None, call=f, **k)
BX = [.3, .3, .5, .5]

# ---------- test ----------
def test_level():
    for w, g, want in [('SEN VIỆT', 'SEN VIET', 'fail'), ('Phở Bò', 'Phở Bờ', 'fail'), ('Kem dưỡng', 'KEM DƯỠNG', 'pass'), ('Kem dưỡng', 'Kem Dưỡng', 'soft'), ('iPhone', 'IPHONE', 'soft'), ('eBay', 'Ebay', 'soft'), ('Nike', 'NIKE', 'pass'),
                       ('450 ml', '450ml', 'pass'), ('450 ml', '1450 ml', 'fail'), ('1.200.000đ', '1,200,000đ', 'soft'), ('1.200.000đ', '1.200.00đ', 'fail'), ('1.5 L', '15 L', 'fail'), ('Giảm 30%', 'Giảm 30', 'part'), ('30%', '80%', 'fail'), ('1980', '1908', 'fail'),
                       ('hoà tan', 'hòa tan', 'soft'), ('Trà sen\nvàng', 'Trà sen vàng', 'pass'), ('SALE', 'SALE!', 'soft'), ('Mở cửa 8:00', 'Mở cửa 8:00 mỗi ngày', 'soft'), ('980', '1.980', 'fail'), ('Tiếng Việt', 'Tiê\u0301ng Viê\u0323t', 'pass'), ('“Alo”', '"Alo"', 'pass'), ('10 000', '10000', 'soft'), ('$50', '$ 50', 'pass'), ('5 mL', '5 ml', 'soft')]:
        assert J.level(w, g) == want, (w, g, J.level(w, g), want)
    assert J.level('Nike', 'NIKE', True) == 'fail' and J.level('Nike', 'Nike', True) == 'pass'

def test_vote():
    v = J.vote; W = 'SEN VIỆT'
    assert v(None, W) is None and v('null', W) is None and v('?', W) == '?' and v({'a': 1}, W) == '?' and v(True, W) == '?' and v([], W) == '?'
    assert v(['SEN', 'VIỆT'], W) == 'pass' and v('SEN', W) == 'fail' and v(1980, '1980') == 'pass'
    assert v([W, None, W, None], W, 4) == 'pass' and v([W, 'SEN VI', W, W], W, 4) == 'soft' and v([W, 'SEN VIỆP', W, W], W, 4) == 'fail'
    assert v([W, '?', '?', None], W, 4) == 'soft' and v([W, W], W, 4) == 'soft' and v(W, W, 4) == 'soft' and v([None] * 4, W, 4) is None and v([None], W, 4) == '?'

def test_sau_nganh():
    """Sáu ngành, năm loại mục: hai lần khớp thì giữ kết quả."""
    for k, (mieng, items, wrong) in enumerate([
        ('giày', [it('chu', 'text', 'Chữ ở lưỡi giày?', 'AERO 2'), it('mau', 'color', 'Đế màu gì?', 'Đế màu trắng')], 'Đế màu đen'),
        ('ngân hàng', [it('chu', 'text', 'Lãi suất ghi trên thẻ?', '5,5%/năm'), it('so', 'count', 'Mấy thẻ?', 'Có hai thẻ')], 'Có ba thẻ'),
        ('mỹ phẩm', [it('chu', 'text', 'Tên trên lọ?', 'Sérum Đêm'), it('look', 'look', 'Lọ bằng gì?', 'Lọ thủy tinh mờ')], 'Lọ nhựa bóng'),
        ('khách sạn', [it('chu', 'text', 'Biển ghi gì?', 'Mây Resort'), it('look', 'look', 'Phòng nhìn ra đâu?', 'Phòng nhìn ra biển')], 'Phòng nhìn ra phố'),
        ('phần mềm', [it('chu', 'text', 'Nút ghi gì?', 'Dùng thử 14 ngày'), it('mau', 'color', 'Nút màu gì?', 'Nút màu tím')], 'Nút màu xám'),
        ('đồ ăn', [it('chu', 'text', 'Giá bao nhiêu?', '49.000đ'), it('lam', 'action', 'Tay làm gì?', 'Tay rắc hành lên bát')], 'Tay cầm đũa')]):
        for p in (A, V):
            w, e = items[0]['expected'], items[1]; n = 8 if p == V else 1; rd = {items[0]['question']: [w] * n if n > 1 else w}
            f = Fake(one(('chu', 'pass', w, BX), (e['id'], 'pass', e['expected'], BX)), rd, good); r = run(p, items, f); assert st(r) == {'chu': 'pass', e['id']: 'pass'} and len(f.log) == 2, (mieng, r)
            f = Fake(one(('chu', 'fail', 'XYZ', BX), (e['id'], 'fail', wrong, BX)), {items[0]['question']: ['XYZ'] * n if n > 1 else 'XYZ'}, pick(wrong)); r = run(p, items, f); assert st(r) == {'chu': 'fail', e['id']: 'fail'}, (mieng, r)
            assert {'seen', 'evidence', 'read', 'box', 't', 'first'} <= set(r['results']['chu'])

def test_bo_sot():
    """Lần 1 cho đạt mà lần 2 thấy khác thì không được đạt im lặng."""
    I = [it('mau', 'color', 'Mũ màu gì?', 'Mũ màu vàng'), it('chu', 'text', 'Áo ghi gì?', 'Đội 7')]; o = one(('mau', 'pass', 'vàng', BX), ('chu', 'pass', 'Đội 7', BX))
    r = run(A, I, Fake(o, {'Áo': 'Đội 1'}, bad)); assert st(r) == {'mau': 'unsure', 'chu': 'unsure'} and 'Lần 1' in r['results']['mau']['evidence']
    for x in ('both', None, 'c', 'AB'): assert st(run(A, I, Fake(o, {'Áo': 'Đội 7'}, lambda a, b: x))) == {'mau': 'unsure', 'chu': 'pass'}, x
    assert st(run(A, I, Fake(one(('mau', 'fail', 'Mũ màu cam', BX), ('chu', 'fail', 'Đội 1', BX)), {'Áo': 'Đội 7'}, pick('Mũ màu vàng')))) == {'mau': 'unsure', 'chu': 'unsure'}

def test_seen_rong():
    I = [it('mau', 'color', 'Mũ màu gì?', 'Mũ màu vàng')]
    for seen in ('', 'Mũ màu vàng', None):
        f = Fake(one(('mau', 'fail', seen, BX)), choose=bad); assert st(run(A, I, f)) == {'mau': 'fail'} and 'Không đúng như câu sau: Mũ màu vàng' in f.t2

def test_khong_lo_dap_an():
    f = Fake(one(('nam_1984', 'pass', '1984', BX)), {'Năm': '1984'}, good); run(A, [it('nam_1984', 'text', 'Năm in trên thùng có phải 1984 không?', '1984')], f); assert '1984' not in f.t2

def test_vang_mat():
    I = [it('chu', 'text', 'Tên quán?', 'Quán Nhỏ', must=True), it('ghe', 'color', 'Ghế màu gì?', 'Ghế màu đỏ', must=True), it('den', 'look', 'Đèn kiểu gì?', 'Đèn lồng')]; o = one(('chu', 'na', ''), ('ghe', 'na', ''), ('den', 'na', ''))
    r = run(A, I, Fake(o, choose=bad)); assert st(r) == {'chu': 'fail', 'ghe': 'fail', 'den': 'na'}, st(r)
    assert set(st(run(A, I, Fake(o, choose=bad), must=[])).values()) == {'na'}               # prompt không đưa chủ thể vào khung
    assert st(run(A, I, Fake(o, choose=bad), must=['den'])) == {'chu': 'na', 'ghe': 'na', 'den': 'fail'}
    assert set(st(run(A, I, Fake(o, choose=bad), scan=False)).values()) == {'na'}            # kiểm file cha để truy gốc
    assert set(st(run(A, I, Fake(o, {'Tên': 'Quán Nhỏ'}, good))).values()) == {'unsure'}       # lần 2 lại thấy có
    K = 'Không có chữ thừa'; assert st(run(A, [it('cam', 'look', 'Có chữ thừa không?', K, must=True)], Fake(one(('cam', 'na', '')), choose=lambda a, b: K))) == {'cam': 'unsure'}  # điều cấm không bị biến thành lỗi thiếu
    f = Fake(one(('lam', 'na', ''))); assert st(run(A, [it('lam', 'action', 'Xe chạy đi đâu?', 'Xe rẽ trái', must=True, applies='video')], f)) == {'lam': 'na'} and len(f.log) == 1

def test_nguon():
    I = [it('nguoi', 'look', 'Có cùng một người với nguồn không?', 'Cùng một người với nguồn', needs='reference'), it('ao', 'color', 'Áo màu gì?', 'Áo màu xanh')]; o = one(('nguoi', 'pass', 'giống', BX), ('ao', 'fail', 'Áo màu nâu', BX))
    f = Fake(o); r = run(A, [I[0]], f); assert st(r) == {'nguoi': 'na'} and 'nguoi' not in str(f.log[0][-1])      # file gốc
    ch = lambda a, b: next(x for x in (a, b) if 'Áo màu nâu' in x) if 'Áo' in a + b else good(a, b)
    for p in (A2, V2):
        f = Fake(o, choose=ch); r = run(A, I, f, parents=[dict(file=p, use='người mẫu')]); assert st(r) == {'nguoi': 'pass', 'ao': 'fail'} and len(f.log) == 2
        for c in f.log: t = '\n'.join(x.get('text', '') for x in c); assert 'người mẫu' in t and 'FILE NGUỒN chỉ dùng cho' in t
        assert 'nguồn mắc cùng lỗi thì vẫn là "fail"' in str(f.log[0]) and 'BC2' in str(f.log[0]) and f.images(0) == 2
    f = Fake(one(('ao', 'pass', 'xanh', BX)), choose=good); run(A, I[1:], f, parents=[dict(file=A2, use='x')]); assert f.images(0) == 1 and 'FILE NGUỒN' not in str(f.log) and 'BC2' not in str(f.log[0])
    N = one(('nguoi', 'na', '')); P = dict(parents=[dict(file=A2, use='người mẫu')])
    assert st(run(A, I[:1], Fake(N, choose=pick('không có chủ thể')), must=['nguoi'], **P)) == {'nguoi': 'fail'}
    assert st(run(A, I[:1], Fake(N, choose=pick('không có phần')), must=[], **P)) == {'nguoi': 'na'}
    f = Fake(o, choose=good); run(V, I, f, parents=[dict(file=A2, use=f'u{k}') for k in range(7)]); assert f.images(0) == 5  # 3 ảnh riêng, 1 ảnh ghép, 1 video
    try: run(A, I, Fake(o), parents=[dict(file=D + '/mat.png', use='')]); assert 0
    except J.JudgeError: pass

def test_ngoai_checklist():
    x = lambda c, **k: dict(dict(code=c, wrong='Tay có sáu ngón', right='Tay có năm ngón', right_en='Five fingers', box=BX, t='00:01'), **k); I = [it('m', 'count', 'Mấy người?', 'Có một người')]; o = ('m', 'pass', 'một', None)
    r = run(V, I, Fake(one(o, other=[x('Q1'), x('Q1')]), choose=lambda a, b: a if 'sáu' in a else b if 'sáu' in b else good(a, b))); assert len(r['found']) == 1 and r['found'][0]['t'] == 1 and set(r['found'][0]) == {'question', 'expected', 'en', 'evidence', 'code', 'box', 't'} and not r['doubt']
    r = run(A, I, Fake(one(o, other=[x('Q1'), x('CP1', wrong='Cảnh sáu người đánh nhau'), x('XX'), x('Q2', right=''), 'rác', x('Q2', wrong=None)]), choose=lambda a, b: next((y for y in (a, b) if 'đánh nhau' in y), None) or good(a, b) if 'ngón' not in a + b else pick('năm')(a, b)))
    assert not r['found'] and [d['code'] for d in r['doubt']] == ['XX', 'Q2', 'Q1', 'CP1'], r['doubt']
    for k in J.SCAN: assert all(c in J.RULE or c in J.evaluate.rules() for c in J.SCAN[k].split())
    from error_codes import M; assert all('-' not in c or c in M for k in J.SCAN for c in J.SCAN[k].split())
    assert 'Q9' in J.unchecked('video') and 'Q9' not in J.unchecked('image') and 'BC2' in J.unchecked('image') and 'BC2' not in J.unchecked('image', True)

def test_side():
    I = [it('m', 'count', 'Mấy người?', 'Có một người')]; o = ('m', 'pass', 'một', None); S = 'Mất cái bàn'
    for p, q in ((A, A2), (V, V2)):
        sua = lambda x: (lambda a, b: x(a, b) if 'BẢN CŨ' in a + b else good(a, b))
        for side, ch, want, doubt in ((S, pick(S), S, 0), (S, pick('vẫn như BẢN CŨ.'), None, 1), (S, lambda a, b: None, S, 0), (None, pick('vẫn như BẢN CŨ.'), None, 0), ('Không có.', pick('Không đúng'), None, 1)):
            f = Fake(one(o, side=side), choose=sua(ch)); r = run(p, I, f, compare=q, fix=['Có một người']); assert r['side'] == want and len(r['doubt']) == doubt and f.images(0) == 2, (side, r['side'], r['doubt'])

def test_tra_loi_hong():
    I = [it('a', 'color', 'Màu?', 'Màu đỏ'), it('b', 'text', 'Chữ?', 'XIN CHÀO')]; P = one(('a', 'pass', 'đỏ', BX), ('b', 'pass', 'XIN CHÀO', BX)); U = {'a': 'unsure', 'b': 'unsure'}
    for bad1 in ('xin lỗi, tôi không giúp được', '{}', dict(results='x'), dict(results=[1, None, {'id': 'la', 'status': 'pass'}]), dict(results=[dict(id='a', status=1), dict(id='b', status=['pass'])])): assert st(run(A, I, Fake(bad1, {'Chữ': 'XIN CHÀO'}, good))) == U, bad1
    assert st(run(A, I, Fake(one(('a', 'pass', '', None), ('a', 'fail', 'xanh', None), ('b', 'PASS', '', [410, 20, 580, 940])), {'Chữ': 'XIN CHÀO'}, good))) == {'a': 'unsure', 'b': 'pass'}
    f = Fake(lambda n: {} if n == 1 else P, {'Chữ': 'XIN CHÀO'}, good); assert st(run(A, I, f)) == {'a': 'pass', 'b': 'pass'} and len(f.log) == 3
    for two in ('không', {}, dict(read=[], choose='a'), dict(read={'m1': {'x': 1}}, choose={'m2': True})): assert st(run(A, I, Fake(P, two=two))) == U, two
    assert st(run(V, I[1:], Fake(one(('b', 'pass', '', BX)), {'Chữ': 'XIN CHÀO'}))) == {'b': 'unsure'}  # video phải đọc theo từng giây
    for e in (dict(error=dict(code=403, message='refused')), TimeoutError('chậm'), dict(choices=[])):
        try: run(A, I, Fake(lambda n: e)); assert 0
        except J.JudgeError as x: assert 'Chưa chấm được' in str(x)

def test_file_hong():
    I = [it('a', 'color', 'Màu?', 'Màu đỏ')]; open(D + '/hong.png', 'wb').write(b'abc'); open(D + '/hong.mp4', 'wb').write(b'abc'); open(D + '/rong.png', 'wb'); f = Fake({})
    for p in ('mat.png', 'hong.png', 'hong.mp4', 'rong.png', 'la.gif'):
        try: run(f'{D}/{p}', I, f); assert 0, p
        except J.JudgeError: pass
    assert not f.log  # biết hỏng trước khi tốn tiền
    for p in (img('ảnh sản phẩm.jpg'), img('b.jpeg'), clip('phim dọc.mp4', w=180, h=320)): assert st(run(p, I, Fake(one(('a', 'pass', 'đỏ', BX)), choose=good))) == {'a': 'pass'}
    ok = Fake(one(('a', 'pass', 'đỏ', BX)), choose=good); assert [d['code'] for d in run(A, I, ok, aspect='9:16')['doubt']] == ['CP3-1'] and not run(A, I, ok, aspect='4:3')['doubt'] and not run(A, I, ok, aspect='auto')['doubt']

def test_video():
    p = clip('chop.mp4', 120, (50, 53)); assert any(50 / 30 - .01 <= t <= 53 / 30 for t, _ in J.frames(p, 8)); assert len(J.frames(p, 8)) == 8 and 1.0 in [t for t, _ in J.frames(p, 8, [1.0])] and len(J.frames(clip('ngan.mp4', 3), 8)) == 3
    I = [it(f'c{k}', 'text', f'Dòng {k}?', f'Chữ {k}') for k in range(4)]; f = Fake(one(*[(f'c{k}', 'pass', '', BX) for k in range(4)]), {f'Dòng {k}': [f'Chữ {k}'] * 8 for k in range(4)}); r = run(V, I, f); assert set(st(r).values()) == {'pass'} and f.images(1) == 7, f.images(1)
    for k, want in ((1, 'pass'), (2, 'unsure')):  # chữ cụt ở giây chỉ có ảnh cắt thì bỏ qua, ở giây có cả frame thì phải hỏi
        L = ['Chữ 0'] * 8; L[k] = 'Ch'; assert st(run(V, I[:1], Fake(one(('c0', 'pass', '', BX)), {'Dòng 0': L}))) == {'c0': want}
    f = Fake(one(('c0', 'fail', '', BX)), {'Dòng 0': ['Chữ 0'] * 5 + ['Chữ 9'] * 3}); x = run(V, I[:1], f)['results']['c0']; assert x['status'] == 'fail' and x['t'] > 1

def test_vung_cat():
    assert J.box([410, 20, 580, 940]) == [.41, .02, .58, .94] and J.box('abcd') is None and J.box([.5, .5, .5, .5]) is None and J.box([0, 0, 50, 50]) is None and J.box(None) is None and J.box([0, 0, float('nan'), 1]) is None
    I = [it(f'c{k}', 'text', f'Dòng {k}?', f'Chữ {k}') for k in range(12)]; rd = {f'Dòng {k}?': f'Chữ {k}' for k in range(12)}
    f = Fake(one(*[(f'c{k}', 'pass', '', [.08 * k, .1, .08 * k + .03, .2]) for k in range(12)]), rd); assert set(st(run(A, I, f)).values()) == {'pass'} and f.images(1) == 8  # đầy đủ + 6 + 1 ảnh ghép
    f = Fake(one(('c0', 'pass', '', [9, 9]), ('c1', 'pass', '', None)), rd); run(A, I[:2], f); assert f.images(1) == 1  # vùng cắt sai thì vẫn còn ảnh đầy đủ

BRIEF = '''Khai trương phòng gym Lửa Đỏ tại quận 7.
Áp phích ghi "Tập 30 ngày" và giá 499.000đ, chữ màu trắng trên nền đen.
Có đúng hai người tập. Không khí mạnh mẽ.
Người tập phải giống nhau ở mọi file.'''
def bi(i, kind, e, q, **k): return dict(dict(id=i, kind=kind, question=f'Hỏi {i}?', expected=e, en='x', quote=q, applies='all'), **k)
def test_chu_doi_nghia():
    L = J.level
    for a, b in (('MIỄN PHÍ', 'KHÔNG MIỄN PHÍ'), ('50%', 'LÊN ĐẾN 50%'), ('50%', 'Giảm tối đa 50%'), ('499.000đ', 'Chỉ từ 499.000đ'), ('Free shipping', 'No free shipping'), ('50% off', 'UP TO 50% OFF'), ('áp dụng', 'chưa được áp dụng')): assert L(a, b) == 'fail', (a, b)
    for a, b in (('MIỄN PHÍ', 'Giao hàng MIỄN PHÍ'), ('50%', 'Giảm 50%'), ('MIỄN PHÍ', 'Không lo phí ship, MIỄN PHÍ đổi trả'), ('50', 'No. 50'), ('Không đường', 'Trà Không đường')): assert L(a, b) == 'soft', (a, b)
    assert L('499.000đ', 'CHỈ TỪ 499.000đ', quote='giá chỉ từ "499.000đ"') == 'soft' and L('Không đường', 'Không đường') == 'pass'  # brief có ghi thì không phải lỗi
    assert J.vote(['50%', 'Lên đến 50%'], '50%', 2) == 'fail'
def test_brief():
    L = [bi('chu', 'text', 'TẬP 30 NGÀY', 'ghi "Tập 30 ngày"', must=True), bi('mau', 'color', 'Chữ màu trắng', 'chữ màu trắng'), bi('mau', 'color', 'Nền màu đen', 'nền đen', question='Nền màu gì?'), bi('nguoi', 'la', 'Có hai người', 'Có đúng hai người tập'), bi('lap', 'count', 'Có hai người', 'đúng hai người'),
         bi('moi_1', 'look', 'Cùng một người ở mọi file', 'Người tập phải giống nhau ở mọi file', needs='reference'), bi('bia', 'look', 'Có tạ', 'phải có tạ'), bi('gia', 'text', '399.000đ', 'giá 499.000đ'), bi('rong', 'look', '', 'nền đen'), 'rác']
    keep, drop = B.compile(BRIEF, call=Fake(dict(items=L, notes=[dict(type='vague', quote='Không khí mạnh mẽ', why='cảm tính'), dict(type='info', quote='bịa ra', why='')], conflicts=[])))
    assert [k['id'] for k in keep] == ['chu', 'mau', 'mau_2', 'nguoi', 'm_moi_1'] and keep[0]['expected'] == 'Tập 30 ngày' and keep[0]['must'] and keep[3]['kind'] == 'look' and keep[4]['needs'] == 'reference' and 'needs' not in keep[0]
    by = lambda t: [d['quote'] for d in drop if d['type'] == t]; assert len(by('rejected')) == 4 and by('vague') == ['Không khí mạnh mẽ'] and not by('info') and by('uncovered') == ['Khai trương phòng gym Lửa Đỏ tại quận 7', 'Áp phích ghi "Tập 30 ngày" và giá 499.000đ'] and not by('conflict'), drop
    assert [d['quote'] for d in B.coverage('Nút ghi "Mua ngay", giảm 20% cho khách mới', [dict(expected='Có nút và giảm giá', quote='Nút ghi "Mua ngay", giảm 20% cho khách mới')])] == ['Mua ngay', '20%']
    keep, drop = B.compile('Logo ở góc trái. Logo ở góc phải.', call=Fake(dict(items=[bi('a', 'look', 'Logo ở góc trái', 'Logo ở góc trái', question='Logo ở đâu?'), bi('b', 'look', 'Logo ở góc phải', 'Logo ở góc phải', question='Logo ở đâu?')]))); assert [d['type'] for d in drop] == ['conflict']
    for x in ({}, dict(items=[]), dict(items='x')):
        try: B.compile(BRIEF, call=Fake(x)); assert 0
        except ValueError: pass

def test_preflight():
    C = [bi('chu', 'text', 'Tập 30 ngày', ''), bi('nguoi', 'count', 'Có hai người', '', must=True), bi('quay', 'action', 'Máy quay lùi', '', applies='video')]
    N = [dict(id='g', kind='image', prompt='Poster with "Tap 30 ngay", one athlete', parents=[]), dict(id='c', kind='video', prompt='same poster, moving', parents=['g']), dict(id='nv', kind='image', prompt='character sheet', parents=[]), dict(id='logo', kind='asset')]
    X = lambda n, i, q: dict(node=n, item=i, quote=q, why='')
    f = Fake(dict(conflicts=[X('g', 'nguoi', 'one athlete'), X('g', 'nguoi', 'three athletes'), X('g', 'quay', 'Poster'), X('la', 'nguoi', 'x'), X(['g'], {}, 1)], present=dict(g=['chu', 'nguoi', 'quay', 'la'], c=['chu', 'nguoi', 'quay'], nv=[], la=['chu'])))
    r = B.preflight_full(C, N, call=f); assert len(r['conflicts']) == 1 and r['must'] == dict(g=['chu', 'nguoi'], c=['chu', 'nguoi', 'quay'], nv=[])
    assert [(w['node'], w['item'], w['type']) for w in r['warnings']] == [('g', 'nguoi', 'unproven'), ('g', 'chu', 'missing'), ('g', None, 'extra'), ('nv', 'nguoi', 'missing')], r['warnings']
    assert B.preflight(C, N, call=f) == r['conflicts'] and B.preflight_full(C, N, call=Fake(dict(conflicts=[])))['must'] == {}
    try: B.preflight(C, N, call=Fake({'x': 1})); assert 0
    except ValueError: pass

def test_giao_dien_cu():
    r = J.check(A, [it('a', 'color', 'Màu?', 'Màu đỏ')], 'image', True, False, [], 'thu', Fake(one(('a', 'pass', 'đỏ', BX)), choose=good)); assert isinstance(r, tuple) and len(r) == 3 and r[0]['a']['status'] == 'pass' and r[1] == [] and r[2] is None
    assert J.O.spent() > 0 and J.O.LEDGER.startswith(D)

def test_muc_doc_lap_va_so_dinh_don_vi():
    """Chữ in sai chỉ làm sai một mục; số dính đơn vị không bị báo thiếu; số thiếu thật vẫn báo."""
    import brief
    for gia, so in (('690.000đ', '690.000'), ('250g', '250'), ('19:30', '19:30'), ('-20%', '20%')):
        o = dict(items=[dict(id='a', kind='text', question='Chữ gì?', expected=gia, quote=f'in "{gia}"'), dict(id='b', kind='color', question=f'Thẻ "{gia}" màu gì?', expected=f'Thẻ in "{gia}" màu trắng.', en=f'The tag "{gia}" is white.', quote='thẻ màu trắng')])
        go = lambda t: brief.compile(t, call=lambda b: dict(choices=[dict(message=dict(content=json.dumps(o)))], usage=dict(cost=0)))
        k, d = go(f'Có thẻ màu trắng, in "{gia}".'); assert gia not in k[1]['expected'] + k[1]['question'] + k[1]['en'] and k[0]['expected'] == gia and not [x for x in d if x['type'] == 'exact'], (gia, d)
        assert any(x['type'] == 'exact' and '77' in x['quote'] for x in go(f'Có thẻ màu trắng, in "{gia}", mã 77.')[1]) or any('77' in x['quote'] for x in go(f'Có thẻ màu trắng, in "{gia}", mã 77.')[1])

if __name__ == '__main__':
    t0, hong = time.time(), 0
    for k, f in list(globals().items()):
        if k.startswith('test_'):
            try: f(); print('đạt ', k)
            except Exception: hong += 1; import traceback; print('HỎNG', k); traceback.print_exc()
    print(f'{hong} hỏng, {time.time() - t0:.1f} giây'); sys.exit(bool(hong))
