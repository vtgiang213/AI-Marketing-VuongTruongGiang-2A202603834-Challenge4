"""Thử luật bằng bộ tạo giả lập. File = tập mục đang sai, viết dạng 'a,b'. File con thừa hưởng lỗi của mọi cha, cộng lỗi riêng."""
import json, os, random, campaign as C
from concurrent.futures import ProcessPoolExecutor
IT = ['logo', 'chu', 'mau', 'tay']; COST = dict(image=1, video=4, asset=0); KIDS = ['a', 'b', 'c', 'd', 'v']; J = lambda x: ','.join(sorted(x)); U = lambda r: set(filter(None, r.split(',')))
def spec(files=None, two=False):
    n = [dict(id='sp', kind='asset', ref=''), dict(id='goc', kind='image', parents=['sp'], prompt='G')] + ([dict(id='nv', kind='image', parents=[], prompt='N')] if two else [])
    n += [dict(id=k, kind='video' if k == 'v' else 'image', parents=(['a'] if k == 'v' else ['goc']) + (['nv'] if two and k in 'bv' else []), prompt=k) for k in KIDS]
    for x in n:
        if files and x['id'] in files: x['ref'] = J(files[x['id']])
    return dict(name='t', checklist=[dict(id=i, question=i, expected=i, kind='text' if i == 'chu' else 'look') for i in IT], nodes=n)
def play(s, born={}, stubborn=(), unsure=(), hidden=(), new_bug=None, side=0, limit=300):
    """hidden: lỗi không có trong checklist, chỉ bước quét tìm ra. side: số bản sửa đầu bị đổi ngoài ý muốn."""
    js = []; hid = {}
    for _ in range(limit):
        s = json.loads(json.dumps(s)); play.s = s; j = C.next_job(s); js.append(j)  # qua JSON mỗi bước: trạng thái luôn lưu và nạp lại được
        if j['do'] == 'check':
            f = U(j['ref']); R = {c: dict(status='unsure' if (j['node'], c) in unsure else 'fail' if (hid.get(c, c)) in f else 'pass') for c in j['items']}
            new = [h for h in hidden if h in f and h not in [hid[c] for c, r in R.items() if c in hid]] if j['scan'] else []; k = len(s['checklist'])
            C.checked(s, j, R, [dict(code='Q5-4', question=h, expected='khong', evidence=h) for h in new], 'đổi nền' if j['compare'] is not None and side > 0 else None); side -= j['compare'] is not None
            for h, c in zip(new, s['checklist'][k:]): hid[c['id']] = h
        elif j['do'] == 'generate':
            i = j['node']; f = set().union(*(U(r['ref']) for r in j['refs']), set(born.get(i, ())) if j['why'] == 'tạo mới' else set()) - {hid.get(c, c) for c in j['fix'] if (i, c) not in stubborn}
            f |= {c for c in j['fix'] if (i, c) in stubborn}  # lỗi lì: cách nào cũng còn
            if new_bug and j['fix']: f.add(new_bug); new_bug = None
            C.made(s, j, J(f))
        else: return s, j, js
    raise AssertionError('không dừng')
S = lambda files=None, b=999, two=False: C.new(spec(files, two), b, COST); gen = lambda js: [j['node'] for j in js if j['do'] == 'generate']; clean = lambda s: not any(C.fails(s, i) for i in s['nodes'])
def full(goc=(), **k): d = dict(sp=[], goc=goc, **{x: set(goc) | set(k.get(x, ())) for x in KIDS}); d['v'] = d['a'] | set(k.get('v', ())); return d
T = []
def t(name, ok): assert ok, name; T.append(name)
def base():
    s, e, js = play(S(full())); t('bộ sạch: không tạo lại gì', e['do'] == 'done' and not gen(js))
    t('file brand không bị kiểm khi chưa cần', not any(j['node'] == 'sp' for j in js if j['do'] == 'check'))
    s, e, js = play(S(full(['logo']))); t('gốc sai: sửa gốc trước, rồi mọi con', clean(s) and gen(js)[0] == 'goc' and sorted(gen(js)) == sorted(['goc'] + KIDS) and gen(js).index('a') < gen(js).index('v'))
    s, e, js = play(S(full(a=['chu']))); t('lỗi ở giữa: chỉ sửa nhánh đó', clean(s) and gen(js) == ['a', 'v'])
    s, e, js = play(S(full(['logo'], b=['chu']))); t('lỗi thừa hưởng và lỗi riêng: chỉ tạo lại một lần', clean(s) and gen(js).count('b') == 1)
    f = full(['logo']); f['b'] = []; s, e, js = play(S(f)); t('con không dính lỗi: giữ nguyên', 'b' not in gen(js) and clean(s))
    s, e, js = play(S({**full(['logo']), 'sp': ['logo']})); t('file brand cung cấp sai: hỏi người', e['do'] == 'ask_human' and not gen(js) and e['questions'][0]['node'] == 'sp')
    two = {**full(), 'nv': ['mau'], 'b': ['mau'], 'v': ['mau']}; s, e, js = play(S(two, two=True)); t('hai cha: chỉ sửa đúng cha sai', clean(s) and sorted(gen(js)) == ['b', 'nv', 'v'])
    two = {**full(['mau']), 'nv': ['mau']}; s, e, js = play(S(two, two=True)); t('hai cha cùng sai: sửa cả hai rồi mới tạo con', clean(s) and {'goc', 'nv'} == set(gen(js)[:2]) and gen(js).count('b') == 1)
    s, e, js = play(S(full(['logo'])), stubborn=[('goc', 'logo')]); m = [j['mode'] for j in js if j['do'] == 'generate']; t('sửa hỏng: đổi cách, hai lần thì hỏi người', e['do'] == 'ask_human' and m == ['edit_previous', 'rebuild'])
    s, e, js = play(S(full(a=['chu'])), unsure=[('goc', 'chu')]); t('chưa chắc trên đường truy: hỏi người', e['do'] == 'ask_human' and not gen(js))
    s, e, js = play(S(full(b=['chu'])), new_bug='tay'); t('bản mới thêm lỗi: bỏ', [v['accepted'] for v in s['nodes']['b']['versions']] == [True, False, True] and clean(s))
    s, e, js = play(S(full(b=['chu'])), side=1); t('bản mới đổi thứ không được đổi: bỏ', [v['accepted'] for v in s['nodes']['b']['versions']] == [True, False, True] and clean(s))
    s, e, js = play(S(full(['x'])), hidden=['x']); t('lỗi ngoài checklist cũng truy được về gốc', clean(s) and gen(js)[0] == 'goc')
    s, e, js = play(S({'sp': []}), born={'goc': ['logo']}); t('đang tạo: chặn ở gốc, con không phải làm lại', clean(s) and len(gen(js)) == 7)
    s, e, js = play(S(full(['logo']), 3)); t('hết credits: dừng', e['do'] == 'stop' and s['spent'] <= 3)

# ---- Luật chọn cách sửa. Bộ tạo giả lập chỉ thấy đúng những gì có trong yêu cầu: prompt, ảnh đính kèm, chữ cần in ----
# mỗi ngành: 5 loại mục, mỗi mục gồm (loại, yêu cầu tiếng Anh, giá trị đúng, giá trị sai, câu trong prompt trái với yêu cầu)
DOMAIN = dict(
 giay=[('text', 'The tongue tag of the running shoe reads "ZEPHYR 7".', 'ZEPHYR 7', 'ZEPHIR 7', 'The tongue tag says ZEPHIR 7.'), ('count', 'Exactly two running shoe units stand on the track.', '2', '3', 'Three units stand side by side.'), ('color', 'The sole of the running shoe is orange.', 'orange', 'blue', 'The sole is ocean blue.'), ('look', 'The running shoe has a knitted upper.', 'knitted', 'leather', 'Its upper is polished leather.'), ('action', 'The runner ties the laces of the running shoe.', 'ties', 'jumps', 'The runner jumps over a hurdle.')],
 quan_an=[('text', 'The menu board above the noodle bowl reads "Phở bò 65.000đ".', 'Phở bò 65.000đ', 'Phở bò 56.000đ', 'The menu board lists Phở bò 56.000đ.'), ('count', 'There are three chopstick pairs beside the noodle bowl.', '3', '1', 'One lonely chopstick pair.'), ('color', 'The noodle bowl has a blue rim.', 'blue', 'red', 'A bright red rim.'), ('look', 'The noodle bowl is topped with basil.', 'basil', 'cheese', 'Topped with melted cheese.'), ('action', 'The chef pours broth into the noodle bowl.', 'pours', 'stirs', 'The chef stirs with a ladle.')],
 bao_hiem=[('text', 'The document held by the family is titled "An Tâm 24/7".', 'An Tâm 24/7', 'An Tam 24/7', 'The document has the title An Tam 24/7.'), ('count', 'The family has exactly four members.', '4', '5', 'Five smiling members.'), ('color', 'The umbrella over the family is green.', 'green', 'black', 'A large black umbrella.'), ('look', 'The family sits in a hospital lobby.', 'hospital', 'beach', 'They relax in a beach lobby.'), ('action', 'The father of the family signs the document.', 'signs', 'waves', 'The father waves at the camera.')],
 game=[('text', 'The banner behind the dragon reads "SEASON IX".', 'SEASON IX', 'SEASON XI', 'The banner reads SEASON XI.'), ('count', 'The dragon has two heads.', '2', '1', 'All its heads but one are hidden.'), ('color', 'The wings of the dragon are violet.', 'violet', 'gold', 'Its wings are gold.'), ('look', 'The dragon wears a crystal crown.', 'crystal', 'wooden', 'A wooden crown.'), ('action', 'The dragon breathes ice.', 'ice', 'fire', 'It breathes fire.')],
 khach_san=[('text', 'The key card of the hotel room shows "Room 1207".', 'Room 1207', 'Room 1270', 'A key card with Room 1270 on it.'), ('count', 'The hotel room has one double bed.', '1', '2', 'Two double beds.'), ('color', 'The curtains of the hotel room are beige.', 'beige', 'purple', 'Heavy purple curtains.'), ('look', 'The window of the hotel room faces the mountains.', 'mountains', 'city', 'A window over the city.'), ('action', 'A guest opens the balcony door of the hotel room.', 'opens', 'sleeps', 'A guest sleeps.')],
 may_cay=[('text', 'The side panel of the tractor reads "AGRO-450X".', 'AGRO-450X', 'AGRO-540X', 'The side panel says AGRO-540X.'), ('count', 'The tractor has four headlights.', '4', '2', 'Two round headlights.'), ('color', 'The hood of the tractor is yellow.', 'yellow', 'grey', 'A matte grey hood.'), ('look', 'The tractor has rubber tracks.', 'tracks', 'wheels', 'Rubber wheels.'), ('action', 'The tractor plows a straight furrow.', 'plows', 'parks', 'It parks beside the furrow.')],
 sach=[('text', 'The cover of the storybook reads "Chú Gấu Đi Học".', 'Chú Gấu Đi Học', 'Chú Gầu Đi Học', 'On its cover: Chú Gầu Đi Học.'), ('count', 'Five stars surround the title on the storybook.', '5', '4', 'Four little stars.'), ('color', 'The spine of the storybook is pink.', 'pink', 'white', 'A plain white spine.'), ('look', 'The storybook lies on a woolen blanket.', 'woolen', 'plastic', 'A plastic blanket.'), ('action', 'A child turns a page of the storybook.', 'turns', 'closes', 'A child closes it.')])
KINDS = ['text', 'count', 'color', 'look', 'action']
canon = lambda j: (' '.join(j['prompt'].lower().split()), frozenset((json.dumps(r['ref'], sort_keys=True), ' '.join(r['use'].lower().split())) for r in j['refs']), frozenset(j['typography']))

def world(dom, files, contra=(), assets=1, gen=None, budget=9999, conflicts=()):
    """goc -> a, b; a -> v (video); hai cần cả goc và nv. files: {file: các loại mục đang sai}, None là chưa tạo file nào. contra: (file, loại) có câu trái yêu cầu trong prompt."""
    X = {k: x for k, *x in DOMAIN[dom]}; sp = [f'sp{n}' for n in range(assets)]; nodes = []
    for i, k, p in [(p, 'asset', []) for p in sp] + [('goc', 'image', sp), ('nv', 'image', []), ('a', 'image', ['goc']), ('b', 'image', ['goc']), ('hai', 'image', ['goc', 'nv']), ('v', 'video', ['a'])]:
        nodes.append(dict(id=i, kind=k, parents=p, aspect='1:1', prompt=f'A studio scene with soft light, take {i}.' + ''.join(' ' + X[c][3] for f, c in contra if f == i)))
        if k == 'asset' or files is not None: nodes[-1]['ref'] = dict(id=f'{i}#0', v={c: X[c][2 if c in (files or {}).get(i, ()) else 1] for c in KINDS})
    L = [dict(id=c, kind=c, question=c, expected=X[c][1] if c == 'text' else f'mô tả {c}', en=X[c][0]) for c in KINDS]
    return C.new(dict(name=dom, checklist=L, nodes=nodes, conflicts=[dict(node=f, item=c, quote=X[c][3]) for f, c in conflicts], **(dict(generator=gen) if gen else {})), budget, dict(image=1, video=2, asset=0)), X

def render(j, X, how, rnd, n):
    """copy: ảnh đính kèm có lỗi thì lỗi bị chép lại, câu trái trong prompt cũng thắng yêu cầu, chi tiết không ai nhắc tới thì mất. obey: luôn theo yêu cầu. noisy: hên xui. lì: mỗi lần sai một kiểu."""
    v = {}
    for c in KINDS:
        en, ok, bad, against = X[c]; seen = [r['ref']['v'][c] for r in j['refs']]; asked = en in j['prompt'] or ok in j['typography']; copied = next((x for x in seen if x != ok), None)
        if how == 'obey' and asked: v[c] = ok
        elif copied: v[c] = copied
        elif how == 'copy' and against in j['prompt']: v[c] = bad
        else: v[c] = ok if asked or seen else 'lost'
        if how == 'noisy': v[c] = ok if rnd.random() < .6 else bad if rnd.random() < .5 else f'9{n}'
        if how == 'lì' and c in j['fix']: v[c] = f'9{n}'
    return dict(id=f"{j['node']}#{n}", v=v)

def drive(s, X, how='copy', rnd=random, limit=300):
    """Chạy tới khi dừng, soát sau từng bước những luật phải luôn đúng, không dựa vào cách repair.py tự kiểm."""
    sent = {}; js = []; g = C.gen(s); bad = lambda r: {c for c in KINDS if r['v'][c] != X[c][1]}; now = lambda n: n['versions'][n['cur']]['ref']
    for n in range(1, limit):
        s = json.loads(json.dumps(s)); j = C.next_job(s)
        if j['do'] == 'check':
            R = {c: dict(status='pass') if (x := j['ref']['v'][c]) == X[c][1] else dict(status='fail', seen=f'thấy {x}', read=x if c == 'text' else None, seen_en=x if n % 2 else None, box=[.4, .4, .6, .5]) for c in j['items']}
            C.checked(s, j, R, side='đổi nền' if how == 'noisy' and j['compare'] is not None and rnd.random() < .2 else None)
            V = [x for x in s['nodes'][j['node']]['versions'] if x['accepted']]; assert all(bad(b['ref']) < bad(a['ref']) for a, b in zip(V, V[1:])), 'nhận bản xấu hơn'
        elif j['do'] == 'generate':
            js.append(j); i = j['node']; N = s['nodes'][i]; k = canon(j); assert k not in sent.setdefault(i, set()), ('gửi lại yêu cầu tương đương', i, j['mode']); sent[i].add(k)
            assert j['kind'] in g['kinds'] and (g['max_refs'] is None or len(j['refs']) <= g['max_refs']) and (g['typography'] or not j['typography']) and N['tries'] < C.MAX_TRY
            assert not (j['kind'] == 'video' and any(r['node'] == i for r in j['refs'])), 'video cũ không được làm ảnh đính kèm'
            assert {p for p in N['parents'] if not bad(now(s['nodes'][p]))} <= {r['node'] for r in j['refs']}, 'mất nguồn đúng'
            if j['mode'] in ('rebuild', 'respec', 'simplify'): assert all(X[c][0] in j['prompt'] for c in KINDS if C.st(s, i, c) == 'pass' or c in j['fix']), 'mất mục đang đúng'
            C.made(s, j, render(j, X, how, rnd, n)); assert s['spent'] <= s['budget']
        else:
            if j['do'] == 'done': assert all(n['cur'] is not None and not bad(now(n)) for n in s['nodes'].values() if n['kind'] != 'asset'), 'báo xong khi còn lỗi'
            return s, j, js
    raise AssertionError('không dừng')

modes = lambda G, i: [j['mode'] for j in G if j['node'] == i]
def policy():
    for d in DOMAIN:
        for c in KINDS:
            every = {k: [c] for k in ('goc', 'a', 'b', 'hai', 'v')}; born = ['rebuild', 'respec'] if c in ('count', 'action') else ['edit_previous', 'respec']
            def go(done, how, *a, **k):
                s, X = world(d, *a, **k); s, e, G = drive(s, X, how); assert e['do'] == done, (d, c, e); return X[c], G
            x, G = go('done', 'copy', {'nv': [c], 'hai': [c]}, assets=0); p, q = [j for j in G if j['node'] == 'nv']  # không có file cha
            assert (p['mode'], q['mode']) == ('edit_previous', 'rebuild') and not q['refs'] and modes(G, 'hai') == ['edit_previous', 'from_parents'] and 'Do NOT copy' in p['refs'][0]['use'], (d, c)
            assert c != 'text' or x[2] in p['refs'][0]['use'] and x[1] in q['typography'], d
            x, G = go('done', 'copy', {'v': [c]}); assert modes(G, 'v') == ['rebuild'], (d, c)
            x, G = go('done', 'copy', {'v': [c]}, contra=[('v', c)]); assert modes(G, 'v') == (['rebuild'] if c == 'text' else ['rebuild', 'respec']) and x[3] not in G[-1]['prompt'], (d, c, modes(G, 'v'))
            x, G = go('done', 'copy', {'b': [c]}, contra=[('b', c)]); assert modes(G, 'b') == (['rebuild'] if c == 'text' else born), (d, c, modes(G, 'b'))
            x, G = go('done', 'copy', {'b': [c]}, contra=[('b', c)], conflicts=[('b', c)]); assert all(x[3] not in j['prompt'] for j in G), (d, c)
            x, G = go('ask_human', 'lì', every); m = modes(G, 'goc'); assert len(G) == len(m) == len(set(m)) == 2, (d, c, m)
            x, G = go('ask_human', 'lì', {'v': [c]}); m = modes(G, 'v'); assert len(G) == len(m) == len(set(m)) == 2, (d, c, m)
            x, G = go('done', 'obey', every); assert len(G) == 5, (d, c)
    t(f'{len(DOMAIN)} ngành x 5 loại mục x ảnh và video: lần sau bỏ ảnh đang sai, cắt câu trái trong prompt, hết cách thì hỏi người', True)
    J = dict(kind='image', prompt='Make "A 1.5" big', refs=[dict(ref=1, use='x'), dict(ref=2, use='y')], typography=['P', 'Q']); K = C.R.key
    same = [dict(J, prompt=' make  "A 1.5" BIG'), dict(J, refs=J['refs'][::-1]), dict(J, typography=['Q', 'P'])]; diff = [dict(J, prompt='Make "A 15" big'), dict(J, refs=J['refs'][:1]), dict(J, refs=[dict(ref=1, use='z'), J['refs'][1]]), dict(J, typography=['p', 'Q'])]
    t('yêu cầu tương đương: bỏ qua hoa thường, khoảng trắng, thứ tự; khác ảnh, chú thích, chữ cần in thì là khác', all(K(x) == K(J) for x in same) and all(K(x) != K(J) for x in diff))
    f = lambda v, **k: {'x': dict(status='fail', read=v), **k}; ok = {'x': dict(status='pass')}; O = lambda new, side=None: C.R.outcome(['x'], {'x': dict(id='x', kind='text', expected='AB')}, f('AC'), new, side)
    t('đọc kết quả lần trước', [O(f('AC')), O(f('AD')), O(dict(ok, y=dict(status='fail'))), O(ok, 'đổi nền'), O(ok), O({'x': dict(status='na')})] == ['same', 'other', 'broke', 'side', 'ok', 'other'])
    s, X = world('giay', {'b': ['color']}); j = C.next_job(s)
    while j['do'] == 'check': C.checked(s, j, {c: dict(status='pass' if j['ref']['v'][c] == X[c][1] else 'fail') for c in j['items']}); j = C.next_job(s)
    z = json.loads(json.dumps(s)); C.made(z, j, 'n'); k = C.next_job(z); C.checked(z, k, {c: dict(status='na' if c == 'color' else 'pass') for c in KINDS}); t('chi tiết sai biến mất: không tính là sửa xong', z['nodes']['b']['cur'] == 0)
    C.made(s, j, 'n'); k = C.next_job(s); C.checked(s, k, {c: dict(status='pass') for c in KINDS}, side='đổi nền'); k = C.next_job(s); t('sửa đúng mà đổi thứ khác: vẫn dùng bản cũ, kèm danh sách phải giữ', k['mode'] == 'edit_locked' and X['look'][0] in k['prompt'] and X['look'][0] not in j['prompt'])
    s, X = world('game', {'b': ['text']}, contra=[('b', 'look')]); s, e, G = drive(s, X); t('câu trái làm hỏng mục đang đúng: lần sau cắt câu đó', e['do'] == 'done' and modes(G, 'b') == ['rebuild', 'respec'])
    s, X = world('game', {'b': ['color']}); s['checklist'][2]['code'] = 'Q9-1'; s, e, G = drive(s, X); t('lỗi mà tạo lại hình không giải quyết được: hỏi người, không tốn lượt', e['do'] == 'ask_human' and not G)
    s, X = world('sach', {'b': ['text']}); [s.pop(k) for k in ('generator', 'conflicts')]; s, e, G = drive(s, X); t('state cũ không có trường mới: chạy tiếp được', e['do'] == 'done' and G and G[0]['typography'])
    # khả năng của bộ tạo
    img = dict(kinds=['image'], typography=False, max_refs=6); F = {k: ['text'] for k in ('goc', 'a', 'b', 'hai')}
    s, X = world('may_cay', {**F, 'v': ['text', 'action']}, gen=img); s, e, G = drive(s, X); q = e['questions'][0]; p = q['proposal']
    t('bộ tạo không làm video: sửa hết phần ảnh, rồi đưa yêu cầu viết sẵn cho người', e['do'] == 'ask_human' and {j['node'] for j in G} == set(F) and len(e['questions']) == 1 and q['node'] == 'v' and set(q['item'].split(',')) == {'text', 'action'} and X['text'][1] in p['prompt'] and p['refs'][0]['node'] == 'a')
    t('không có danh sách chữ cần in: chữ nằm ngay trong prompt', all(X['text'][1] in j['prompt'] and not j['typography'] for j in G if 'text' in j['fix']) and 'Exact text: "Q9"' in C.R.need(dict(kind='text', en='A price tag.', expected='Q9')))
    C.made(s, p, dict(id='tay', v={c: X[c][1] for c in KINDS})); s, e, G = drive(s, X); t('người tạo file theo proposal rồi báo lại: xong', e['do'] == 'done' and not G)
    s, X = world('may_cay', None, gen=img); s, e, G = drive(s, X, 'obey'); t('đang tạo mà bộ tạo không làm video: ảnh vẫn được tạo hết, không báo xong', e['do'] == 'ask_human' and {j['node'] for j in G} == {'goc', 'nv', 'a', 'b', 'hai'} and [q['node'] for q in e['questions']] == ['v'])
    s, X = world('khach_san', {'hai': ['color']}, gen=dict(max_refs=2)); s, e, G = drive(s, X); t('thiếu chỗ cho bản cũ: giữ đủ nguồn đúng, đổi cách sửa', e['do'] == 'done' and modes(G, 'hai') == ['rebuild'])
    s, X = world('khach_san', {'hai': ['color'], 'b': ['look']}, gen=dict(max_refs=1)); s, e, G = drive(s, X); t('quá giới hạn mà toàn nguồn đúng: hỏi người, nhánh khác vẫn sửa', [q['node'] for q in e['questions']] == ['hai'] and len(e['questions'][0]['proposal']['refs']) == 2 and modes(G, 'b') == ['rebuild'])
    P = [dict(node=k, bad=[1] * b) for k, b in (('a', 0), ('b', 2), ('c', 1))]; f = C.R.fit(P, P, 2); t('phải bỏ bớt ảnh: bỏ file mang nhiều lỗi nhất và ghi lại', [r['node'] for r in f['refs']] == ['a', 'c'] and f['dropped'] == ['b'] and not f['over'] and C.R.fit(P, P, None)['refs'] == P)
    return T

def graphs(rs):
    n = 0
    for r in rs:
        random.seed(r); pick = lambda p: [c for c in IT + ['x'] if random.random() < p]; w = r % 2 == 0
        F = full(pick(.3), **{k: pick(.2) for k in KIDS}); F.update(dict(nv=pick(.2)) if w else {})
        s, e, js = play(S(F, random.choice([5, 20, 999]), w), stubborn=[(random.choice(KIDS + ['goc']), random.choice(IT))] if r % 3 else (), hidden=['x'], new_bug='tay' if r % 5 == 0 else None, side=r % 7 == 0); n += e['do'] == 'done'
        assert s['spent'] <= s['budget'] and (e['do'] != 'done' or clean(s)), r
    return n
def worlds(rs):
    n = 0
    for r in rs:
        q = random.Random(r); how = ['copy', 'copy', 'obey', 'noisy', 'lì'][r % 5]; easy = r % 10 < 5; b = {k: {c for c in KINDS if q.random() < .2} for k in ('goc', 'nv', 'a', 'b', 'hai', 'v')}
        b['a'] |= b['goc']; b['b'] |= b['goc']; b['hai'] |= b['goc'] | b['nv']; b['v'] |= b['a']
        g = None if easy else dict(kinds=q.choice([['image'], ['image', 'video']]), typography=q.random() < .5, max_refs=q.choice([None, 1, 2, 6]))
        s, X = world(q.choice(list(DOMAIN)), None if r % 11 == 0 else b, contra=[(f, c) for f in b for c in KINDS if q.random() < (.5 if c in b[f] else 0 if easy else .1)], assets=q.choice([0, 1, 2]), gen=g, budget=9999 if easy else q.choice([4, 12, 9999]))
        s, e, G = drive(s, X, how, q); n += e['do'] == 'done'
        assert not (easy and how in ('copy', 'obey')) or e['do'] == 'done', (r, how, e, [(j['node'], j['mode'], j['fix']) for j in G])
    return n

if __name__ == '__main__':
    W = min(8, os.cpu_count() or 1); part = lambda n: [range(k, n, 4 * W) for k in range(4 * W)]  # các phần độc lập nên chạy song song
    with ProcessPoolExecutor(W) as p:
        A, B, P = p.map(graphs, part(4000)), p.map(worlds, part(4000)), p.submit(policy); base(); T += P.result()
        t(f'4.000 đồ thị ngẫu nhiên: luôn dừng, không vượt tiền, báo xong thì sạch lỗi ({sum(A)} bộ xong hẳn)', True)
        t(f'4.000 chiến dịch ngẫu nhiên, bộ tạo hay chép lỗi, nghe lời, hên xui hoặc lì: không gửi lại yêu cầu cũ, không nhận bản xấu hơn ({sum(B)} bộ xong hẳn)', True)
    print('\n'.join('OK ' + x for x in T))
