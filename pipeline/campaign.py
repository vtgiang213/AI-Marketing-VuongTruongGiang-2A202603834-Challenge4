"""Sửa bộ creative ở gốc. Chiến dịch là đồ thị file: mỗi file sinh ra từ một hoặc nhiều file cha (ảnh sản phẩm, nhân vật, bối cảnh...).
File này chỉ ra quyết định: không gọi model, không tiêu credits. next_job() trả về đúng một việc; làm xong thì báo bằng made() hoặc checked().

Trạng thái mỗi mục: pass | fail | unsure | na (chi tiết không xuất hiện trong file)
Mỗi phiên bản nhớ nó được tạo từ phiên bản nào của cha, nên truy gốc đúng cả khi cha đã được sửa sau đó. Cách sửa và câu lệnh gửi bộ tạo nằm ở repair.py."""
import repair as R, triage as T, fix_request as Q
MAX_TRY = 2  # số lần sửa hỏng liên tiếp ở một file trước khi hỏi người
BAD = ('fail', 'unsure')
GEN = dict(kinds=['image', 'video'], typography=True, max_refs=None)  # khả năng của bộ tạo khi spec không khai "generator"

def new(spec, budget, cost):
    N = {}
    for n in spec['nodes']:
        N[n['id']] = dict(n, parents=list(n.get('parents') or []), versions=[], cur=None, tries=0)
    for n in N.values(): assert all(p in N for p in n['parents']), n['id']
    s = dict(name=spec['name'], brief=spec.get('brief', ''), checklist=[dict(c) for c in spec['checklist']], nodes=N, conflicts=list(spec.get('conflicts') or []), second_look=bool(spec.get('second_look')), fix_ratio=spec.get('fix_ratio'), fix_spent=0, generator=dict(spec.get('generator') or {}), budget=budget, cost=cost, spent=0, renders=0, log=[])
    for i in order(s):
        n = N[i]; assert n['kind'] != 'asset' or n.get('ref') is not None, f'asset {i} phải có file'
        if n.get('ref') is not None: n['versions'].append(_ver(s, i, n['ref'], 'có sẵn'))
        if n['kind'] == 'asset': n['cur'] = 0  # file brand cung cấp chỉ kiểm khi đường truy đi tới nó
    return s

def _ver(s, i, ref, why, fix=()): return dict(ref=ref, why=why, fix=list(fix), results={}, checked=False, accepted=None, made_from={p: (len(s['nodes'][p]['versions']) - 1 if s['nodes'][p]['cur'] is None else s['nodes'][p]['cur']) for p in s['nodes'][i]['parents']})
def depth(s, i): return 1 + max((depth(s, p) for p in s['nodes'][i]['parents']), default=0)
def order(s): return sorted(s['nodes'], key=lambda i: depth(s, i))
def item(s, c): return next(x for x in s['checklist'] if x['id'] == c)
def items(s, i):
    k = s['nodes'][i]['kind']; return [c for c in s['checklist'] if k != 'asset' and (i in c['only'] if c.get('only') else c.get('applies', 'all') in ('all', k))]
def st(s, i, c, v=None):
    n = s['nodes'][i]; v = n['cur'] if v is None else v
    return n['versions'][v]['results'].get(c, {}).get('status', 'missing') if v is not None else 'missing'
def routed(s, i, *want): return [c for c, r in s['nodes'][i]['versions'][s['nodes'][i]['cur']]['results'].items() if T.route(item(s, c), r) in want] if s['nodes'][i]['cur'] is not None else []
busy = lambda s, i: i in s.get('flying', {})  # file đang được tạo hoặc chấm; flow.py ghi vào, chạy từng việc một thì luôn rỗng
def held(s, k): return sum(x[k] for x in s.get('flying', {}).values())  # tiền giữ chỗ cho các việc đang chạy
def up_busy(s, i): return any(busy(s, p) or up_busy(s, p) for p in s['nodes'][i]['parents'])
def fails(s, i): return routed(s, i, 'fix')  # các lỗi hệ thống được tự sửa

IN_TIME = {'Q7', 'Q8', 'Q9', 'Q10', 'CP5'}  # nhịp và chuyển động, chuyển shot, tiếng, nhấp nháy: ảnh tĩnh không thể là gốc của lỗi
def trace(s, i, c, v=None):
    """Đi ngược theo đúng phiên bản cha đã dùng. origins: nơi lỗi xuất hiện đầu tiên; need: file cha chưa kiểm mục này; doubt: file cha chưa chắc."""
    out = dict(origins=[], need=[], doubt=[], edges=[])
    moving = T.base(item(s, c)) in IN_TIME; still = lambda n: n['kind'] == 'image' or n['kind'] == 'asset' and not str((n.get('ref') or {}).get('file', '')).lower().endswith(('.mp4', '.mov', '.webm', '.mp3', '.wav'))
    def walk(n, v):
        up = [(p, pv, st(s, p, c, pv)) for p, pv in s['nodes'][n]['versions'][v]['made_from'].items() if not (moving and still(s['nodes'][p]))]
        for p, pv, x in up:
            for k, y in (('need', 'missing'), ('doubt', 'unsure')):
                if x == y and (p, pv) not in out[k]: out[k].append((p, pv))
        F = [(p, pv) for p, pv, x in up if x == 'fail']
        for p, pv in F:
            if (p, n) not in out['edges']: out['edges'].append((p, n))
            walk(p, pv)
        if not F and all(x in ('pass', 'na') for _, _, x in up) and (n, v) not in out['origins']: out['origins'].append((n, v))
    v = s['nodes'][i]['cur'] if v is None else v
    if item(s, c).get('whole'): out['origins'].append((i, v)); return out  # các shot lệch nhau: lỗi chỉ có ở chính file ghép, không truy về file cha
    walk(i, v); return out

def plan(s):
    """groups: lỗi còn sống gộp theo gốc. stale: file con mang lỗi từ một gốc đã sửa. need: mục phải kiểm thêm ở file cha. ask: câu hỏi cho người."""
    G, stale, need, ask = {}, {}, {}, []
    for i in order(s):
        for c in fails(s, i):
            t = trace(s, i, c)
            for p in t['need']: need.setdefault(p, []).append(c) if c not in need.get(p, []) else None
            for p, _ in t['doubt']: ask.append(dict(node=p, item=c, why=f'cần biết file này đúng hay sai để tìm gốc lỗi của {i}'))
            for o, v in t['origins']:
                if s['nodes'][o]['kind'] == 'asset': ask.append(dict(node=o, item=c, why='file brand cung cấp khác với yêu cầu')); continue
                if v != s['nodes'][o]['cur']: stale.setdefault(i, []).append(c); continue
                g = G.setdefault(o, dict(origin=o, items=[], affected=[]))
                if c not in g['items']: g['items'].append(c)
                if i != o and i not in g['affected']: g['affected'].append(i)
    return dict(groups=list(G.values()), stale=stale, need=need, ask=ask)

def dirty(s, i):
    """Còn file cha nào chưa sạch thì chưa được sinh hay sinh lại file này."""
    return any(s['nodes'][p]['kind'] != 'asset' and (s['nodes'][p]['cur'] is None or routed(s, p, 'fix', 'ask') or T.doubts(s, p, 'hold') or dirty(s, p)) for p in s['nodes'][i]['parents'])

def price_of(s, i, fix): n = s['nodes'][i]; return n['fix_cost'] if fix and n.get('fix_cost') is not None else s['cost'][n['kind']]  # vá một đoạn không cùng giá với gen lại cả file
gen = lambda s: {**GEN, **(s.get('generator') or {})}
def _send(s, i, why, q, fix=()):
    """Thành việc generate; hoặc stop khi hết tiền; hoặc câu hỏi kèm proposal (yêu cầu viết sẵn) khi bộ tạo không làm được. Người tạo file đó bằng công cụ khác thì báo bằng made(s, proposal, ref)."""
    n = s['nodes'][i]; k = n['kind']; g = gen(s); over = q.pop('over', 0)
    j = dict(dict(do='generate', node=i, kind=k, aspect=n.get('aspect'), why=why), **q, fix=list(fix)); j.update(dict(duration=n['duration']) if n.get('duration') else {})
    no = f'bộ tạo đang dùng không làm được {k}' if k not in g['kinds'] and q.get('mode') != 'patch' else f'cần đính kèm {len(j["refs"])} ảnh đều là nguồn đúng, bộ tạo chỉ nhận {g["max_refs"]}' if over else None
    if no: return dict(node=i, item=','.join(fix), why=no, proposal=j)
    if s['spent'] + held(s, 'cost') + price_of(s, i, fix) > s['budget']: return dict(do='stop', why='Hết ngân sách credits', node=i)
    if fix and s.get('fix_ratio') and price_of(s, i, fix) > left(s): return dict(node=i, item=','.join(fix), why=f"sửa file này tốn {price_of(s, i, fix):g}, vượt mức còn lại {left(s):g}", tried=[])
    return j

# ---------- mức chi cho phần tự sửa ----------
def allowance(s):
    """Tiền tự sửa không vượt quá fix_ratio lần chi phí tạo cả bộ. Mặc định 1: không có tự sửa thì user cũng phải tự tìm lỗi và tạo lại, tốn ít nhất chừng đó."""
    return s['fix_ratio'] * sum(s['cost'][n['kind']] for n in s['nodes'].values() if n['kind'] != 'asset')
def left(s): return allowance(s) - s.get('fix_spent', 0) - held(s, 'fix')
def price(s): return sum(price_of(s, i, True) for i in order(s) if (s['nodes'][i]['kind'] in gen(s)['kinds'] or s['nodes'][i].get('final')) and s['nodes'][i]['tries'] < MAX_TRY and not busy(s, i) and fails(s, i))

def _create(s, i):
    n = s['nodes'][i]; return _send(s, i, 'tạo mới', dict(mode='create', prompt=n['prompt'], typography=[], **R.fit([dict(node=p['node'], ref=p['ref'], use=p['use']) for p in _parents(s, i)], _parents(s, i), gen(s)['max_refs'])))

def _parents(s, i, fix=()):
    n = s['nodes'][i]; mine = {c['id'] for c in items(s, i)}; out = []
    for p in n['parents']:
        x = s['nodes'][p]['versions'][s['nodes'][p]['cur']]
        out.append(dict(node=p, ref=x['ref'], use=n.get('use', {}).get(p) or 'source: keep it identical', bad=[(item(s, c), r) for c, r in x['results'].items() if r['status'] == 'fail' and c in mine], good=bool(fix) and all(st(s, p, c) == 'pass' for c in fix)))
    return out

def history(s, i, fix):
    """Các lần đã sửa những mục này mà chưa xong, với cùng phiên bản cha: [(cách, kết quả, mục còn sai, mục bị hỏng thêm)]. Gồm cả bản được nhận vì sửa được một phần."""
    n = s['nodes'][i]; V = n['versions']; now = {p: s['nodes'][p]['cur'] for p in n['parents']}; out = []; base = 0
    for v, x in enumerate(V):
        if x.get('mode') not in (None, 'create') and x['checked'] and x['made_from'] == now:
            left = [c for c in fix if c in x['fix'] and x['results'].get(c, {}).get('status') != 'pass']
            if left or v > n['cur'] and set(x['fix']) & set(fix): out.append((x['mode'], R.outcome(x['fix'], {c['id']: c for c in s['checklist']}, V[base]['results'], x['results'], x.get('side')), left, [c for c, r in x['results'].items() if r['status'] in BAD and st(s, i, c) == 'pass']))
        if x['accepted']: base = v
    return out

def _repair(s, i, why, fix, stale=()):
    """Một việc sửa chưa từng gửi, hoặc câu hỏi cho người khi hết cách. stale: các mục sai do cha cũ."""
    if s['nodes'][i].get('final'): return _patch(s, i, why, fix)
    n = s['nodes'][i]; k = n['kind']; cur = n['versions'][n['cur']]; H = history(s, i, fix); F = [(item(s, c), cur['results'][c]) for c in fix]; P = _parents(s, i, fix)
    # điều đã biết ở các bản trước vẫn còn giá trị: chữ sai từng thấy, đoạn đã cắt mà nhờ đó sửa được
    seen = [(item(s, c), r) for v in n['versions'] for c, r in v['results'].items() if r['status'] == 'fail']; past = [q for v in n['versions'] if v['accepted'] for q in v.get('cut') or []]
    known = R.certain(n.get('prompt') or '', seen, past + [q['quote'] for q in s.get('conflicts') or [] if q['node'] == i])
    prompt = R.cut(n.get('prompt') or '', known); maybe = R.suspects(prompt, [item(s, c) for c in dict.fromkeys(fix + [c for h in H for c in h[3]])], items(s, i))
    x = dict(kind=k, prompt=prompt, fix=F, keep=[c for c in items(s, i) if st(s, i, c['id']) == 'pass'], parents=P, old=dict(node=i, ref=cur['ref']) if k == 'image' else None, again={c for h in H for c in h[2]},
             suspects=maybe, history=[h[:2] for h in H], inherited=bool(stale) and set(fix) <= set(stale), clean_parents=any(p['good'] for p in P), cut=known, gen=gen(s))
    sent = {v.get('key') for v in n['versions']}; reason = f'đã sửa {n["tries"]} lần mà chưa đạt'
    if n['tries'] < MAX_TRY:
        for m in R.ladder(x):
            q = R.build(m, x)
            if q['over'] and m in R.OLD: continue  # không đủ chỗ cho cả bản cũ và nguồn đúng: giữ nguồn đúng, đổi cách khác
            j = _send(s, i, why, q, fix)
            if j.get('do') == 'stop' or 'refs' not in (j.get('proposal') or j) or R.key(j.get('proposal') or j) not in sent: return j
        reason = 'không còn cách sửa nào khác với những cách đã thử'
    return dict(node=i, item=','.join(fix), why=reason, tried=[dict(mode=m, outcome=o) for m, o, *_ in H], suspect=known + maybe)

def new_id(s): return f"moi_{sum(y['id'].startswith('moi_') for y in s['checklist']) + 1}"
def riders(s, i):
    """Lỗi nhỏ code đo được chắc chắn: không đủ để gọi một lần sửa riêng, nhưng đã phải sửa video thì sửa luôn."""
    x = s['nodes'][i]['versions'][s['nodes'][i]['cur']]
    for d in x.get('doubt') or []:
        if d.get('measured') and d.get('minor') and not d.get('answer') and not any(y['question'] == d['question'] for y in items(s, i)):
            c = new_id(s); s['checklist'].append(dict(id=c, only=[i], kind='look', question=d['question'], expected=d['expected'], code=d['code'], measured=True, rider=True)); x['results'][c] = dict(status='fail', evidence=d['evidence'], t=d.get('t'), span=d.get('span'), box=None)
    return [c for c, r in x['results'].items() if r['status'] == 'fail' and item(s, c).get('rider')]
def _patch(s, i, why, fix):
    """Video cuối: gửi agent một yêu cầu gồm mọi lỗi, sửa ngay trên video đang có. Lần hai nói thêm lần trước chưa đạt chỗ nào."""
    n = s['nodes'][i]; cur = n['versions'][n['cur']]; P = _parents(s, i); V = n['versions']; last = max((v['batch'] for v in V if v.get('batch')), default=None)
    lost = [v for v in V if last and v.get('batch') == last and v['accepted'] is False] or [v for v in V[n['cur'] + 1:] if v['accepted'] is False][-1:]
    failed = [x for v in lost for x in [*(r.get('evidence') for r in v['results'].values() if r['status'] == 'fail' and not (v.get('span') and r.get('span') and (r['span'][1] <= v['span'][0] or r['span'][0] >= v['span'][1]))), v.get('side'), *(d['evidence'] for d in v.get('doubt') or [] if T.weigh(d) == 'hold')] if x]
    if n['tries'] >= MAX_TRY: return dict(node=i, item=','.join(fix), why=f'đã sửa {n["tries"]} lần mà chưa đạt', tried=failed)
    fix = list(dict.fromkeys([*fix, *riders(s, i)]))
    text = Q.write([(item(s, c), cur['results'][c]) for c in fix], [p['use'] for p in P], cur.get('measures'), failed)
    return _send(s, i, why, dict(mode='patch', prompt=text, typography=[], refs=[dict(node=i, ref=cur['ref'], use='video1'), *(dict(node=p['node'], ref=p['ref'], use=p['use']) for p in P)]), fix)

def new_files(s):
    """Mọi file chưa kiểm. Các việc này độc lập nên chấm song song được."""
    N = s['nodes']; return [dict(do='check', node=i, version=v, ref=x['ref'], items=[c['id'] for c in items(s, i)], scan=True, compare=N[i]['versions'][N[i]['cur']]['ref'] if N[i]['cur'] is not None else None, fix=x['fix'])
                            for i in order(s) if N[i]['kind'] != 'asset' for v, x in enumerate(N[i]['versions']) if not x['checked']]

def next_job(s): return next(jobs(s))
def jobs(s):
    """Các việc làm được ngay, theo thứ tự ưu tiên, bỏ qua file đang bận. Nơi gọi ghi việc vừa nhận vào s['flying'] rồi mới lấy việc tiếp. Việc cuối luôn là ask_human hoặc done."""
    N = s['nodes']
    for j in new_files(s):
        if not busy(s, j['node']): yield j
    for i in order(s):
        w = N[i].get('compare_old')
        if w and not busy(s, i): yield dict(do='check', node=i, version=N[i]['cur'], ref=N[i]['versions'][N[i]['cur']]['ref'], items=w, scan=False, compare=None, fix=[])
    for i in order(s):  # bản sửa agent vừa trả về: ghép và kiểm từng đoạn
        q = N[i].get('queue')
        if q and not busy(s, i) and not N[i].get('compare_old') and all(v['checked'] for v in N[i]['versions']):
            z = q['zones'][0]; yield dict(do='generate', mode='graft', node=i, kind=N[i]['kind'], why=f"nhận đoạn {z['span'][0]:g}–{z['span'][1]:g} giây", fix=z['fix'], span=z['span'], raw=q['raw'], old=q['old'], base=N[i]['versions'][N[i]['cur']]['ref'], skip=q['skip'], prompt='', refs=[])
    P = plan(s); ask = list(P['ask'])
    for (p, v), c in P['need'].items():
        if not busy(s, p): yield dict(do='check', node=p, version=v, ref=N[p]['versions'][v]['ref'], items=c, scan=False, compare=None, fix=[])
    doubt = {(a['node']) for a in ask}
    if s.get('second_look'):  # chưa chắc thì tự xem thêm một lượt trước khi làm phiền user; file sắp phải làm lại thì khỏi xem
        for i in order(s):
            L = [c for c in routed(s, i, 'ask') if st(s, i, c) == 'unsure' and not N[i]['versions'][N[i]['cur']]['results'][c].get('looked')]
            if L and N[i]['kind'] != 'asset' and (i in doubt or not fails(s, i)) and not busy(s, i): yield dict(do='look', node=i, version=N[i]['cur'], ref=N[i]['versions'][N[i]['cur']]['ref'], items=L)
    todo = []; heavy = lambda i, L: min(('block', 'must', 'warn').index(T.level(item(s, c))) for c in L)
    tight = bool(s.get('fix_ratio')) and price(s) > left(s)  # không đủ tiền sửa hết thì sửa lỗi nặng trước
    for g in sorted(P['groups'], key=lambda g: (heavy(g['origin'], g['items']) if tight else 0, depth(s, g['origin']))):
        o = g['origin']
        if dirty(s, o) or o in P['stale']: continue
        hard = [c for c in fails(s, o) if T.base(item(s, c)) in R.HUMAN and not (T.base(item(s, c)) == 'BC5' and T.from_brief(item(s, c)))]; fix = [c for c in fails(s, o) if c not in hard]
        if hard and not busy(s, o): ask.append(dict(node=o, item=','.join(hard), why='tạo lại hình không sửa được loại lỗi này'))
        if fix: todo.append((o, lambda o=o, fix=fix: _repair(s, o, 'sửa ở gốc', fix)))
    todo += [(i, lambda i=i: _repair(s, i, 'cha đã sửa', fails(s, i), P['stale'][i])) for i in sorted(order(s), key=lambda i: heavy(i, P['stale'][i]) if tight and i in P['stale'] else 0) if i in P['stale'] and not dirty(s, i)]
    todo += [(i, lambda i=i: _create(s, i)) for i in order(s) if N[i]['kind'] != 'asset' and not N[i]['versions'] and not dirty(s, i)]
    for i, f in todo:  # việc nào cần người thì để lại hỏi sau, làm tiếp nhánh khác
        if busy(s, i) or up_busy(s, i): continue  # nguồn đang được sửa hoặc kiểm thì chờ, không tạo từ bản có thể sắp bị thay
        j = f()
        if 'do' in j: yield j
        else: ask.append(j)
    for i in order(s):  # file còn lỗi phải làm lại thì chưa hỏi gì về nó
        if N[i]['kind'] != 'asset' and i not in doubt and not fails(s, i): ask += [dict(node=i, item=c, why='có thể là ý muốn của user' if st(s, i, c) == 'fail' else 'đã xem lại mà vẫn chưa chắc', evidence=N[i]['versions'][N[i]['cur']]['results'][c].get('evidence')) for c in routed(s, i, 'ask')] + [dict(node=i, item='', doubt=k, why=d['why'], evidence=d['evidence']) for k, d in T.doubts(s, i, 'hold', 'ask')]
    yield dict(do='ask_human', questions=ask) if ask else dict(do='done', renders=s['renders'], spent=s['spent'])

def pay(s, job): c = price_of(s, job['node'], job['fix']); s['spent'] += c; s['renders'] += 1; s['fix_spent'] = s.get('fix_spent', 0) + (c if job['fix'] else 0)
def received(s, job, ref, zones):
    """Agent trả về cả video đã sửa. Chưa nhận gì: từng đoạn sẽ được ghép vào bản đang dùng, kiểm riêng, rồi nhận hoặc bỏ riêng."""
    n = s['nodes'][job['node']]; pay(s, job); n['queue'] = dict(raw=ref, old=n['versions'][n['cur']]['ref'], skip=[z['span'] for z in zones], zones=zones, batch=s['renders'])
def made(s, job, ref):
    n = s['nodes'][job['node']]
    if job.get('mode') == 'graft':
        q = n['queue']; q['zones'].pop(0); n['versions'].append(dict(_ver(s, job['node'], ref, job['why'], job['fix']), mode='graft', key=None, cut=[], batch=q['batch'], span=job['span'], raw=q['raw']))
        if not q['zones']: del n['queue']
        return
    pay(s, job)
    n['versions'].append(dict(_ver(s, job['node'], ref, job['why'], job['fix']), **({'made_from': dict(job['made_from'])} if job.get('made_from') else {}), mode=job['mode'], key=R.key(job), cut=job.get('cut') or []))

def checked(s, job, results, found=(), side=None, doubt=()):
    """results: {mục: {status, ...}}. found: lỗi ngoài checklist đã được xác nhận [{question, expected, evidence, code}]. side: thay đổi ngoài ý muốn so với bản cũ, hoặc None."""
    i, v = job['node'], job['version']; n = s['nodes'][i]; x = n['versions'][v]
    for c in job['items']: x['results'][c] = results.get(c) or dict(status='unsure', evidence='bộ chấm không trả lời')
    for f in found:
        c = f"moi_{sum(y['id'].startswith('moi_') for y in s['checklist']) + 1}"; s['checklist'].append(dict(id=c, only=[i], kind='look', question=f['question'], expected=f['expected'], en=f.get('en'), code=f.get('code'), **{k: f[k] for k in ('whole', 'measured', 'ambiguous') if f.get(k)})); x['results'][c] = dict(status='fail', evidence=f['evidence'], box=f.get('box'), t=f.get('t'), **{k: f[k] for k in ('span', 'parts') if f.get(k)})
    x['doubt'] = list({(d.get('code'), d['evidence']): d for d in [*(x.get('doubt') or []), *doubt][::-1]}.values())[::-1]
    if n['kind'] == 'asset': return
    if job.get('scan'): x['checked'], x['side'] = True, side
    n['compare_old'] = None; _decide(s, i)

def looked(s, job, answers):
    """Kết quả lượt xem thêm: {mục: pass | fail | unsure}."""
    R_ = s['nodes'][job['node']]['versions'][job['version']]['results']
    for c in job['items']: R_[c].update(looked=True, status=answers.get(c) if answers.get(c) in ('pass', 'fail') else 'unsure'); s['log'].append(dict(node=job['node'], item=c, looked=R_[c]['status']))

holds = lambda x: {d.get('code') for d in x.get('doubt') or [] if T.weigh(d) == 'hold'}
def _decide(s, i):
    """Nhận bản mới khi bớt lỗi, không thêm lỗi mới và không đổi thứ không được đổi. Không thì giữ bản cũ."""
    n = s['nodes'][i]; v = len(n['versions']) - 1; x = n['versions'][v]
    if not x['checked'] or x['accepted'] is not None: return
    b = {c for c, r in x['results'].items() if r['status'] in BAD or r['status'] == 'na' and c in x['fix']}  # chi tiết sai mà biến mất thì chưa phải là sửa xong
    if n['cur'] is None: ok = True
    else:
        O = n['versions'][n['cur']]['results']; Z = x.get('span'); apart = lambda r: Z and r.get('span') and (r['span'][1] <= Z[0] or r['span'][0] >= Z[1])
        for c in list(x['results']):  # ngoài đoạn vừa ghép, hình là của bản cũ: kết quả cũng phải như bản cũ
            if c in O and c not in x['fix'] and O[c]['status'] in BAD and apart(O[c]): x['results'][c] = dict(O[c])
            elif c not in O and apart(x['results'][c]):
                r = x['results'][c]; same = any(q['status'] == 'fail' and q.get('span') and q['span'][0] < r['span'][1] and r['span'][0] < q['span'][1] and item(s, k).get('code') == item(s, c).get('code') for k, q in O.items())
                if same: del x['results'][c]; s['checklist'].remove(item(s, c))  # lỗi đã biết của bản cũ, chỉ được tả bằng lời khác
                else: O[c] = dict(r)
        b = {c for c, r in x['results'].items() if r['status'] in BAD or r['status'] == 'na' and c in x['fix']}; miss = [c for c in b if c not in O]
        if miss: n['compare_old'] = miss; return  # lỗi mới thấy có thể đã có từ bản cũ: kiểm bản cũ rồi mới so
        ok = b < {c for c, r in O.items() if r['status'] in BAD} and not x.get('side') and holds(x) <= holds(n['versions'][n['cur']])  # nghi vấn nặng mới xuất hiện thì không nhận
        for c in O: x['results'].setdefault(c, dict(O[c], carried=True)) if ok and O[c]['status'] in ('pass', 'na') else None
    x['accepted'] = ok; s['log'].append(dict(node=i, version=v, why=x['why'], mode=x.get('mode'), bad=sorted(b), side=x.get('side'), accepted=ok, renders=s['renders'], spent=s['spent']))
    mates = [y for y in n['versions'][:v] if x.get('batch') and y.get('batch') == x['batch'] and y['accepted'] is False]  # các đoạn đã bỏ trong cùng một lần agent sửa: chỉ tính là một lần hỏng
    if ok: n['cur'] = v
    if n.get('final') and x.get('batch'):  # video cuối: mỗi yêu cầu gửi agent là một lần sửa, kể cả khi chỉ một phần được nhận
        if not any(y.get('batch') == x['batch'] and y['accepted'] is not None for y in n['versions'][:v]): n['tries'] += 1
    elif ok: n['tries'] = n['tries'] if mates or n.get('queue') else 0
    elif not mates: n['tries'] += 1

def answer_doubt(s, i, k, error):
    """Người trả lời một nghi vấn ở bản đang dùng. error: đúng là lỗi, khi đó nó thành một mục phải sửa."""
    x = s['nodes'][i]['versions'][s['nodes'][i]['cur']]; d = x['doubt'][k]; d['answer'] = 'lỗi' if error else 'ổn'; s['log'].append(dict(node=i, doubt=d.get('code'), answered=d['answer']))
    if error:
        c = f"moi_{sum(y['id'].startswith('moi_') for y in s['checklist']) + 1}"; code = d.get('code') if d.get('code') != 'side' else None
        s['checklist'].append(dict(id=c, only=[i], kind='look', question=f"File có còn lỗi này không: {d['evidence']}", expected=f"Không còn lỗi: {d['evidence']}", code=code)); x['results'][c] = dict(status='fail', evidence=d['evidence'], by='người', box=d.get('box'), t=d.get('t'), **({'span': d['span']} if d.get('span') else {}))

def answer(s, i, c, status, expected=None, span=None, seen=None):
    """Người chốt một mục chưa chắc ở bản đang dùng. expected: kết quả đúng do người chọn, ví dụ logo viết kiểu nào. span: 'đầu-cuối' (giây) của đoạn đang sai, seen: đoạn đó đang ra sao."""
    if expected:
        x = item(s, c); x.update({'question': f'Mọi shot có vật này đã đúng như sau chưa: {expected}'} if x.get('ambiguous') and x['kind'] != 'text' else {}, expected=expected, ambiguous=False)
    assert status in ('pass', 'fail'); r = s['nodes'][i]['versions'][s['nodes'][i]['cur']]['results'][c]; r.update(status=status, by='người', **({'span': (S := [float(y) for y in span.split('-')]), 't': S[0]} if span else {}), **({'evidence': seen} if seen else {})); s['log'].append(dict(node=i, item=c, answered=status))
