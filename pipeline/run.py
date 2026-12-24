"""Vòng chạy của một chiến dịch. Trạng thái lưu sau mỗi bước ở <thư mục>/state.json, dừng giữa chừng thì chạy tiếp được.
  python run.py <thư mục> start [--bo-qua]             đọc brief.txt thành checklist (nếu chưa có), soát prompt; có chỗ trái nhau thì dừng, --bo-qua để vẫn chạy
  python run.py <thư mục> nghia <từ> <nghĩa>           user chọn nghĩa cho từ hiểu được nhiều cách
  python run.py <thư mục> auto [--duyet-goc]           tạo và chấm cùng lúc (flow.py), truy gốc, sửa tới khi xong hoặc cần người. --duyet-goc: ảnh gốc phải được người duyệt mới sinh file con
  python run.py <thư mục> next                         như auto nhưng dừng trước mỗi lần tạo file (dùng cho công cụ gọi bằng tay như Dream)
  python run.py <thư mục> made <mã file> <file>        báo file vừa tạo bằng tay
  python run.py <thư mục> approve <file>...            người duyệt ảnh gốc
  python run.py <thư mục> answer <file> <mục> pass|fail [kết quả đúng] [giây đầu-giây cuối] [đang sai thế nào]     nghi vấn thì <mục> là nghi:<số doubt>; pass là không phải lỗi
  python run.py <thư mục> recheck <file>               chấm lại đúng các phần lần trước chưa chấm được
  python run.py <thư mục> status"""
import json, os, sys, time, campaign as C, final_video, flow, graft, judge, memory, brief, generate, dream, ambiguity as nghia, triage
from concurrent.futures import ThreadPoolExecutor
D, cmd, arg = sys.argv[1], sys.argv[2], sys.argv[3:]; F = D + '/state.json'; at = lambda f: os.path.join(D, f); MAKER = os.environ.get('BO_TAO', 'nano')  # nano | dream
rd = lambda p: json.load(open(p, encoding='utf-8'))
def wr(o, p): t = p + '.tmp'; json.dump(o, open(t, 'w', encoding='utf-8'), ensure_ascii=False, indent=1); os.replace(t, p)
show = lambda o: print(json.dumps(o, ensure_ascii=False, indent=1))

def length(f): c = judge.cv2.VideoCapture(f); return c.get(7) / (c.get(5) or 25)
def do_check(s, j, **more):
    """Chuẩn bị ở luồng chính, trả về hàm để chạy ở luồng khác."""
    n = s['nodes'][j['node']]; x = n['versions'][j['version']]; f = at(j['ref']['file'])
    P = [dict(file=at(s['nodes'][p]['versions'][v]['ref']['file']), use=(n.get('use') or {}).get(p, '')) for p, v in x['made_from'].items() if s['nodes'][p]['versions']]
    A = dict(zip(('file', 'items', 'kind', 'scan', 'compare', 'fix', 'tag'), (f, [C.item(s, c) for c in j['items']], judge.kind_of(f), j['scan'] and n['kind'] != 'asset', j['compare'] and at(j['compare']['file']), [C.item(s, c)['expected'] for c in j['fix']], f"{os.path.basename(os.path.abspath(D))}/{j['node']}@{j['version'] + 1}")), parents=P, must=n.get('must'), aspect=n.get('aspect'))
    if A['kind'] == 'video' and (n.get('final') or length(f) > final_video.PART):  # video cuối, hoặc clip dài: chia đoạn, so các shot, đo kỹ thuật
        cur = n['versions'][n['cur']]['results'] if n['cur'] is not None and j['compare'] else {}; span = [cur.get(c, {}).get('span') for c in j['fix']]  # có mục không rõ giây thì chấm lại cả video
        A = dict(A, scan_all=A.pop('scan'), compare_to=A.pop('compare'), tech=n.get('tech'), prior=cur, spans=[x['span']] if x.get('span') else span if span and all(span) else (), again=j['fix'])
        part = {k for v in n['versions'][-1:] for c in j['items'] for k in v['results'].get(c, {}).get('parts') or {}}
        if not j['scan'] and part: A.update(only=sorted(part), prior=None)  # xem bản cũ có lỗi mới thấy hay không: chỉ cần đúng đoạn thấy lỗi
    A.update(more); do = final_video.check if 'scan_all' in A else judge.check_full
    def work(): t = time.time(); r = do(**A); return dict(r, sec=round(time.time() - t, 1))
    return work

def join(s, j):
    out = f"{j['node']}_ghep_{len(s['nodes'][j['node']]['versions']) + 1}.mp4"
    def work(): r = graft.build(at(j['base']['file']), at(j['old']['file']), at(j['raw']['file']), [j['span']], j['skip'], at(out)); return dict(ref=dict(id=out, file=out), usd=0, colour=r)
    return work

def tell(s, j, r):
    if 'error' in r: print('KHÔNG CHẤM ĐƯỢC' if j['do'] == 'check' else 'KHÔNG TẠO ĐƯỢC', j['node'], r['error'], flush=True); return
    if j['do'] == 'generate': v = s['nodes'][j['node']]['versions'][-1]; print(f"tạo {v['ref']['file']}: {j['why']}, cách {j['mode']}, sửa {j['fix']}, ${v['usd']:.3f}, {v['gen_sec']:.0f}s", flush=True); return
    x = s['nodes'][j['node']]['versions'][j['version']]
    print(f"kiểm {j['node']}@{j['version'] + 1} ({r['sec']}s):", {c: (y['status'], y.get('evidence')) for c, y in r['results'].items() if y['status'] in C.BAD} or 'đạt hết', *(['| lỗi ngoài checklist:', [y['evidence'] for y in r['found']]] if r['found'] else []), *(['| đổi ngoài ý muốn:', r['side']] if r['side'] else []), *(['| nghi vấn:', [(y['code'], y['evidence']) for y in r['doubt']]] if r['doubt'] else []), '| nhận' if x.get('accepted') else '| BỎ' if x.get('accepted') is False else '', flush=True)

def check_all(s):
    """Chấm mọi thứ đang chờ. File nào chấm xong thì lưu, file nào gọi hỏng thì báo và dừng."""
    while True:
        L = C.new_files(s)
        if not L:
            j = C.next_job(s)
            if j['do'] != 'check': return j
            L = [j]
        def one(j):
            try: return j, do_check(s, j)()
            except RuntimeError as e: return j, dict(error=str(e))
        with ThreadPoolExecutor(judge.AT_ONCE) as p: out = list(p.map(one, L))
        for j, r in out:
            if 'error' not in r: flow.apply(s, j, r)
            tell(s, j, r)
        wr(s, F); memory.learn(D, s)
        if any('error' in r for _, r in out): sys.exit(1)

def ask_agent(s, j):
    """Yêu cầu sửa cho agent. Người hoặc Dream gửi đi, xong thì báo file mới bằng made."""
    k = len(s['nodes'][j['node']]['versions']); p = at(f"yeu_cau_sua_{j['node']}_{k}.txt"); open(p, 'w', encoding='utf-8').write(j['prompt']); s['pending'] = j; wr(s, F)
    print(f"Gửi agent yêu cầu trong {p}, kèm: {[r['ref']['file'] for r in j['refs']]}. Có video mới thì chạy: run.py <thư mục> made <mã> <file>\n\n{j['prompt']}")
    q = triage.user_view(s, C); ask = q['questions'] or [dict(question=C.item(s, c)['question'], seen=r.get('evidence'), item=c) for c, r in s['nodes'][j['node']]['versions'][s['nodes'][j['node']]['cur']]['results'].items() if triage.route(C.item(s, c), r) == 'ask']
    lost = [d['evidence'] for _, d in triage.doubts(s, j['node'], 'hold')]
    if lost: print('\nChưa kiểm xong, nên chạy recheck trước khi gửi:', lost)
    if ask: print('\nNên hỏi user trước khi gửi, để gộp vào cùng một lần sửa:'); show(ask)

def waiting(s, j):
    """Các file gốc phải duyệt trước khi làm việc j."""
    N = s['nodes']; up = lambda i: {i} if not N[i]['parents'] else set().union(*map(up, N[i]['parents'])); ok = s.get('approved', {})
    return [i for i in up(j['node']) if i != j['node'] and N[i]['kind'] != 'asset' and ok.get(i) != N[i]['cur']]

if cmd == 'start':
    assert not os.path.exists(F), 'đã có state.json'; S = rd(D + '/chien_dich.json'); stop = False
    if not S.get('checklist'):
        S['brief'] = open(D + '/brief.txt', encoding='utf-8').read(); S['checklist'], S['notes'] = brief.compile(S['brief']); wr(S, D + '/chien_dich.json'); stop = any(x['type'] in ('uncovered', 'exact', 'conflict', 'ambiguous') for x in S['notes'])
        print(len(S['checklist']), 'mục'); [print(' ', c['id'], '|', c['kind'], '|', c['applies'], '|', c['expected'], '|', 'cần nguồn' if c.get('needs') else '') for c in S['checklist']]; print('Không vào checklist:'); [print(' ', x['type'], '|', x['quote'], '|', x['dropped']) for x in S['notes']]
    if nghia.pending(S['checklist']):
        src = lambda ok: [dict(file=at(n['ref']['file']), use=n.get('role') or n['id']) for n in S['nodes'] if n.get('ref') and ok(n)]
        Q = nghia.settle(S['checklist'], src(lambda n: n['kind'] == 'asset')); wr(S, D + '/chien_dich.json'); print('Từ nhiều nghĩa, đã hiểu theo ảnh:', [(c['id'], c['settled']['label'], c['settled']['by']) for c in S['checklist'] if c.get('settled')])
        if Q: print('Cần user chọn nghĩa, rồi chạy: run.py <thư mục> nghia "<từ>" "<nghĩa>"'); show(Q); stop = True
    r = brief.preflight_full(S['checklist'], S['nodes']); S['conflicts'], S['warnings'] = r['conflicts'], r['warnings']
    for n in S['nodes']: n.update(dict(must=r['must'][n['id']]) if n['id'] in r['must'] else {})
    wr(S, D + '/chien_dich.json'); print('Prompt trái brief:'); show(r['conflicts']); print('Nên xem lại:', [(x['node'], x['why']) for x in r['warnings']])
    if (stop or r['conflicts']) and '--bo-qua' not in arg: sys.exit('Sửa chien_dich.json rồi chạy lại, hoặc thêm --bo-qua')
    s = C.new(S, S['budget'], S['cost']); s['conflicts'] = S['conflicts']; s['fix_ratio'] = S.get('fix_ratio', 1); s['generator'] = S.get('generator') or generate.ABLE[MAKER]; memory.recall(D, s); wr(s, F); sys.exit()
if cmd == 'nghia':
    S = rd(D + '/chien_dich.json'); k = nghia.answer(S['checklist'], *arg); assert k, 'không có từ hoặc nghĩa này'; wr(S, D + '/chien_dich.json'); sys.exit(f'đã áp cho {k} mục, chạy lại start')
s = rd(F)
def keep(s): wr(s, F); memory.learn(D, s)
if (k := memory.recall(D, s)): wr(s, F); print('Lỗi từng thấy ở lần kiểm trước, chưa được xem lại:', [C.item(s, c)['expected'] for c in k])
if cmd == 'recheck':
    i = arg[0]; n = s['nodes'][i]; x = n['versions'][n['cur']]; miss = x.get('missing') or sys.exit('không còn phần nào chưa kiểm'); j = dict(do='check', node=i, version=n['cur'], ref=x['ref'], items=[c['id'] for c in C.items(s, i)], scan=True, compare=None, fix=[])
    r = do_check(s, j, prior=x['results'], only=miss)()
    for d in x['doubt']: d.update(answer='đã kiểm lại') if d.get('part') in miss and not d.get('code') and d['part'] not in r['missing'] else None
    t = [*x.get('timing', []), *r['timing']]; flow.apply(s, j, r); x['timing'] = t; s['pending'] = None; keep(s); tell(s, j, r); sys.exit()
if cmd == 'made':
    assert os.path.getsize(at(arg[1])); j = s['pending']; n = s['nodes'][j['node']]; ref = dict(id=arg[0], file=arg[1]); Z = None
    if n.get('final') and j['fix'] and n['cur'] is not None:
        x = n['versions'][n['cur']]; Z = graft.zones({c: x['results'].get(c, {}).get('span') for c in j['fix']}); old = at(x['ref']['file'])
        if Z and not (graft.usable(old, at(arg[1])) and (graft.match(old, at(arg[1]), [z['span'] for z in Z])[2] or 0) <= graft.MATCH): Z = None  # khác khung hình, thời lượng, hoặc màu lệch không đều: chỉ có thể nhận hay bỏ cả video
    if Z: C.received(s, j, ref, Z); print('Nhận theo từng đoạn:', [(z['span'], z['fix']) for z in Z])
    else: C.made(s, j, ref)
    s['pending'] = None; wr(s, F)
elif cmd == 'answer': C.answer_doubt(s, arg[0], int(arg[1][5:]), arg[2] == 'fail') if arg[1].startswith('nghi:') else C.answer(s, *arg); s['pending'] = None if s.get('pending') and s['nodes'][s['pending']['node']].get('final') else s.get('pending'); keep(s)  # chưa gửi yêu cầu sửa thì viết lại, để gộp cả điều user vừa trả lời
elif cmd == 'approve':
    for i in arg: s.setdefault('approved', {})[i] = s['nodes'][i]['cur']
    wr(s, F)
elif cmd == 'auto':
    assert not s.get('pending'), 'còn một file chưa báo kết quả bằng made'
    def make(s, j):
        if j['mode'] == 'graft': return join(s, j)
        out = f"{j['node']}_{len(s['nodes'][j['node']]['versions']) + 1}.{'mp4' if j['kind'] == 'video' else 'png'}"
        return lambda: dict(ref=dict(id=out, file=out), usd=generate.MAKERS[MAKER](j, D, out)['usd'])
    def late(L): print(f'Bộ chấm quá chậm, thôi chờ. CHƯA KIỂM XONG: {L}. Trả cho user bây giờ:'); show(triage.user_view(s, C)); sys.stdout.flush()
    j = flow.run(s, make, do_check, keep, lambda j: dict(do='send_request', job=j) if s['nodes'][j['node']].get('final') and j['fix'] and j['mode'] != 'graft' else waiting(s, j) if '--duyet-goc' in arg else None, lambda j, r: tell(s, j, r), late, flow.Threads(int(os.environ.get('TAO_CUNG_LUC', 4)), judge.AT_ONCE))
    for g in C.plan(s)['groups']: print('GỐC', g['origin'], g['items'], '-> file mang theo:', g['affected'])
    x = s['runs'][-1]; print(f"tổng {x['total']}s, trong đó đang tạo {x['making']}s, user chờ thêm vì kiểm {x['extra']}s")
    for i, n in s['nodes'].items():
        if n.get('final'): L = final_video.coverage(C.items(s, i), n['parents'], n.get('tech')); print(f'{i}: đã kiểm {sum(not v.startswith("chưa") for v in L.values())}/{len(L)} tiêu chí;', {k: v[11:] for k, v in L.items() if v.startswith('chưa')})
    if j['do'] == 'send_request' or j.get('then', {}).get('do') == 'send_request': j = j.get('job') or j['then']['job']; ask_agent(s, j)
    else: show(j)
elif cmd == 'next':
    assert not s.get('pending'), 'còn một file chưa báo kết quả bằng made'
    while True:
        j = check_all(s)
        if j['do'] != 'generate': break
        if j['mode'] == 'graft': r = join(s, j)(); C.made(s, j, r['ref']); s['nodes'][j['node']]['versions'][-1].update(usd=0, colour=r['colour'], gen_sec=0); wr(s, F); continue
        if '--duyet-goc' in arg and (w := waiting(s, j)): j = dict(do='approve', nodes=w); break
        if s['nodes'][j['node']].get('final') and j['fix']: ask_agent(s, j); break
        s['pending'] = j; wr(s, F)
        if MAKER == 'dream':
            try: op, a = dream.payload(j, s['nodes'][j['node']])
            except dream.Refused as e: s['pending'] = None; wr(s, F); sys.exit(f'Dream không nhận: {e}')
            show(dict(operation=op, contractHash=dream.OPS[op]['contractHash'], arguments=a, idempotencyKey=dream.one_key(s['name'], j, len(s['nodes'][j['node']]['versions']) + 1)))
        break
    for g in C.plan(s)['groups']: print('GỐC', g['origin'], g['items'], '-> file mang theo:', g['affected'])
    show(j)
print(f"đã tạo {s['renders']} file; tổng tiền OpenRouter ${judge.O.spent():.4f}")
