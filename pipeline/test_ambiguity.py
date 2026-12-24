"""Luật từ nhiều nghĩa, model giả, không gọi mạng. Ví dụ cố ý lấy nhiều ngành và không chỉ màu sắc."""
import json, re, copy
import test_judge as Z, ambiguity as N, brief as B, triage as T, campaign as C
S = lambda *L: [dict(label=a, expected=b, en=b) for a, b in L]
XANH = lambda vat: S(('xanh lá', vat + ' xanh lá đậm'), ('xanh dương', vat + ' xanh dương đậm'))
def m(i, word, senses, **k): return dict(dict(id=i, kind='look', question=f'{i} thế nào?', expected=word, en=word, ambiguous=True, word=word, senses=senses), **k)
class Eye:
    """Mắt giả: truth = {câu hỏi: chuỗi có trong câu mô tả đúng, hoặc danh sách theo từng lượt}. Luôn chọn theo nội dung, không theo chữ cái."""
    def __init__(s, truth): s.truth, s.log = truth, []
    def __call__(s, body):
        t = [x['text'] for x in body['messages'][0]['content'] if x['type'] == 'text'][-1]; Q = json.loads(re.search(r'^\[.*\]$', t, re.M)[0]); s.log.append(Q); A = []
        for q in Q:
            w = s.truth.get(q['question'].split(' thế nào')[0]); w = w[len(s.log) - 1] if isinstance(w, list) else w
            A.append(dict(id=q['id'], seen='', pick=next((k for k, v in q['options'].items() if w and w in v), 'none')))
        return dict(choices=[dict(message=dict(content=json.dumps(dict(answers=A))))], usage=dict(cost=0))
F = [dict(file=Z.A, use='ảnh sản phẩm')]
def test_nhin_anh():
    L = [m('nap', 'xanh đậm', XANH('nắp')), m('logo', 'xanh đậm', XANH('logo')), m('vat', 'chuột', S(('con vật', 'một con chuột'), ('thiết bị', 'chuột máy tính')))]; e = Eye(dict(nap='lá', logo='lá', vat='máy tính'))
    assert N.settle(L, F, call=e) == [] and [c['expected'] for c in L] == ['nắp xanh lá đậm', 'logo xanh lá đậm', 'chuột máy tính'] and not any(c['ambiguous'] for c in L)
    assert len(e.log) == 2 and list(e.log[0][0]['options'].values()) == list(e.log[1][0]['options'].values())[::-1]  # lượt hai đảo thứ tự
    assert all(T.route(c, dict(status='fail')) == 'fix' for c in L)  # hiểu rồi thì tự sửa được
def test_khong_chac_thi_hoi_mot_cau():
    L = [m('nap', 'xanh đậm', XANH('nắp')), m('logo', 'Xanh đậm', XANH('logo'))]; q = N.settle(copy.deepcopy(L), F, call=Eye(dict(nap=['lá', 'dương'], logo=None))); assert len(q) == 1 and q[0]['options'] == ['xanh lá', 'xanh dương'] and q[0]['items'] == ['nap', 'logo']  # hai lượt lệch: không nhận
    e = Eye({}); assert len(N.settle(copy.deepcopy(L), F, call=e)) == 1 and len(e.log) == 1; assert len(N.settle(L, [], call=Z.no_net)) == 1  # chưa có ảnh: hỏi luôn, không gọi model
    assert T.route(L[0], dict(status='fail')) == 'ask' and N.answer(L, 'xanh đậm', 'Xanh Lá') == 2 and N.questions(L) == [] and L[1]['settled']['by'] == 'user' and N.answer(L, 'xanh đậm', 'đỏ') == 0
def test_cung_tu_va_nguon():
    L = [m('nap', 'xanh đậm', XANH('nắp')), m('hop', 'xanh đậm', XANH('hộp'))]; assert N.settle(L, F, call=Eye(dict(nap='lá'))) == [] and L[1]['expected'] == 'hộp xanh lá đậm'      # ảnh chỉ có nắp: hộp hiểu theo
    L = [m(i, 'xanh đậm', XANH(i)) for i in ('nap', 'ao', 'hop')]; q = N.settle(L, F, call=Eye(dict(nap='lá', ao='dương'))); assert [x['items'] for x in q] == [['hop']]                     # một từ mang hai nghĩa thật: không đoán
def test_tu_brief_den_ket_qua():
    x = Z.bi('nap', 'color', 'Nắp xanh đậm', 'nắp xanh đậm', word='xanh đậm', senses=XANH('Nắp')); y = Z.bi('chu', 'text', 'Mới', 'ghi "Mới"', senses=XANH('a')); z = Z.bi('hop', 'color', 'Hộp đen', 'hộp đen', senses=XANH('a')[:1])
    L, notes = B.compile('Chai có nắp xanh đậm, ghi "Mới", hộp đen.', call=Z.Fake(dict(items=[x, y, z]))); assert [bool(c.get('ambiguous')) for c in L] == [True, False, False] and 'senses' not in L[1]
    assert N.settle(L, F, call=lambda b: Eye({'Hỏi nap?': 'lá'})(b)) == [] and L[0]['expected'] == 'Nắp xanh lá đậm'
    s = C.new(dict(name='t', checklist=L, nodes=[dict(id='a', kind='image', prompt='P', ref='r')]), 9, dict(image=1, video=1, asset=0)); [C.checked(s, j, {i: dict(status='pass') for i in j['items']}) for j in list(C.new_files(s))]
    assert T.user_view(s, C) == dict(ready=['a'], not_ready=[], questions=[], noted=[])
def test_khong_tin_anh_AI_tao():
    import inspect, re as R; src = open('run.py', encoding='utf-8').read(); call = R.search(r'nghia\.settle\((.*?)\); wr', src)[1]; assert "== 'asset'" in call and "!= 'asset'" not in call and 'made' not in inspect.signature(N.settle).parameters
if __name__ == '__main__':
    for k, f in list(globals().items()):
        if k.startswith('test_') and callable(f): f(); print('OK', k)
