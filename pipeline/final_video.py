"""Kiểm video cuối, dù agent gen bằng cách nào: chỉ cần file video và các yêu cầu trong brief. Tiêu chí lấy từ Challenge 3.
Ba phần chạy cùng lúc: code đo kỹ thuật, AI kiểm từng đoạn (mỗi đoạn tối đa PART giây), AI so các shot với nhau.
Kiểm bản đã sửa thì chỉ chấm lại đoạn được sửa; phần còn lại so từng frame với bản cũ bằng code.
  python final_video.py <video>      chỉ chạy phần code: các shot, cách chia đoạn, số đo. Không gọi model"""
import json, os, re, shutil, subprocess, sys, tempfile, time, cv2, numpy as np
from concurrent.futures import ThreadPoolExecutor
import judge as J, evaluate, measure, compare_edit as kiem_sua
PART = 8.0       # giây
FLASH = .1       # giây; shot ngắn hơn mức này nằm giữa hai shot dài thì là frame lạ
DRIFT = 2        # trên thang 255: cả khung hình lệch trung bình quá mức này là đổi màu. Giả định; thử trên máy: nén lại lệch 0,3–0,6, đổi màu 4–5 mức lệch 4,3
LOCAL = 14       # trên thang 255: một ô nhỏ lệch quá mức này là có thứ bị đổi. Giả định
EXCERPT = ' (Đây là một đoạn cắt từ video dài hơn. Chi tiết không xuất hiện trong đoạn này thì ghi "na".)'
SAME = [('BC6', 'logo', 'Cùng một logo hoặc tên thương hiệu xuất hiện ở nhiều ô có viết và vẽ giống nhau không?', 'Logo và tên thương hiệu giống nhau ở mọi shot'),
        ('BC6', 'sản phẩm', 'Cùng một sản phẩm xuất hiện ở nhiều ô có giữ nguyên hình dáng, màu và chi tiết không?', 'Sản phẩm giữ nguyên hình dáng, màu và chi tiết ở mọi shot'),
        ('Q5', 'nhân vật', 'Cùng một nhân vật xuất hiện ở nhiều ô có giữ nguyên khuôn mặt, tóc và trang phục không?', 'Nhân vật giữ nguyên khuôn mặt, tóc và trang phục ở mọi shot')]
whole = lambda x: bool(x.get('whole')) or x.get('kind') == 'action'  # phải xem cả video mới trả lời được

# ---------- đọc video ----------
def scan(p):
    """Các shot [đầu, cuối) theo frame, và các đoạn đen."""
    c = cv2.VideoCapture(p); fps = c.get(5) or 25; L = []
    while True:
        ok, x = c.read()
        if not ok: break
        L.append(cv2.resize(x, (64, 36), interpolation=cv2.INTER_AREA).astype(np.int16))
    if not L: raise J.JudgeError(f'Không mở được video: {p}')
    cut = [0] + [k for k in range(1, len(L)) if np.abs(L[k] - L[k - 1]).mean() > 25] + [len(L)]; dark = [x.mean() < 8 and x.std() < 6 for x in L]; B = []
    for k, d in enumerate(dark):
        if d and (k == 0 or not dark[k - 1]): B.append([k, k])
        if d: B[-1][1] = k + 1
    return dict(fps=fps, n=len(L), shots=list(zip(cut, cut[1:])), black=B)

def split(v, most=PART):
    """Gộp các shot liền nhau thành đoạn không quá most giây; shot dài hơn thì cắt đều."""
    m = most * v['fps']; out = []
    for a, b in v['shots']:
        if b - a > m: k = int(np.ceil((b - a) / m)); e = np.linspace(a, b, k + 1).round().astype(int).tolist(); out += [list(x) for x in zip(e, e[1:])]
        elif out and b - out[-1][0] <= m: out[-1][1] = b
        else: out.append([a, b])
    return [tuple(x) for x in out]

def cut(p, a, b, out):
    r = subprocess.run([measure.FF, '-v', 'error', '-y', '-i', p, '-vf', f'trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS', '-an', '-c:v', 'libx264', '-crf', '14', '-pix_fmt', 'yuv420p', out], capture_output=True, text=True, errors='replace')
    if r.returncode or not os.path.exists(out): raise J.JudgeError(f'Không cắt được đoạn {a}-{b}: {r.stderr[:200]}')
    return out

def board(p, v, out, most=16):
    """Một ảnh ghép, mỗi shot một frame theo thứ tự thời gian; còn chỗ thì shot dài có hai."""
    S = [s for s in v['shots'] if s[1] - s[0] >= .2 * v['fps']] or v['shots']; at = {(a + b) // 2 for a, b in sorted(S, key=lambda s: s[0] - s[1])[:most]}
    for a, b in sorted(S, key=lambda s: s[0] - s[1]):
        if len(at) + 1 <= most and b - a >= 3 * v['fps']: at |= {a + (b - a) // 5}
    c = cv2.VideoCapture(p); L = []
    for k in sorted(at):
        c.set(1, k); ok, x = c.read()
        if ok: L.append((f'{k / v["fps"]:.1f}s', x))
    g = J.sheet(L, 4 if L[0][1].shape[0] > L[0][1].shape[1] else 3); open(out, 'wb').write(cv2.imencode('.png', g)[1].tobytes()); return out

# ---------- code đo ----------
def technical(p, v, tech=None, aspect=None):
    """Lỗi đo được bằng code. block: trái yêu cầu ghi rõ, tự sửa được. Còn lại có thể là cố ý nên hỏi."""
    tech = dict(tech or {}); d = tempfile.mkdtemp(); f = v['fps']
    try: m = measure.check(p, d)
    finally: shutil.rmtree(d, ignore_errors=True)
    m['format'] = p.rsplit('.', 1)[-1].lower(); plat = tech.get('platform'); prof = json.loads(evaluate.rd(f'{evaluate.ROOT}/platform_profiles.json'))[plat] if plat else None
    brief = {k: tech[k] for k in ('duration', 'audio_required', 'lufs') if k in tech}; brief.update(dict(aspect_ratio=aspect) if aspect and ':' in str(aspect) else {}); F, NA = evaluate.code_checks(m, brief, prof); out = []
    def add(code, a, b, ev, want, sure): out.append(dict(code=code, question=f'Có đúng không: {want}', expected=want, evidence=ev, t=round(a, 2), span=[round(a, 2), round(b, 2)], box=None, whole=True, **(dict(measured=True) if sure else dict(ambiguous=True))))
    for x in F: add(x['code'], x['start'], x['end'], x['evidence'], x['basis'], x['level'] == 'block' or x['code'] == 'CP3' and bool(aspect) and 'Brief ghi' in x['basis'])
    for a, b in m['frozen']:
        if b - a >= 2 and b < m['duration_s'] - .5: add('Q7', a, b, f'Hình đứng yên {b - a:.1f} giây', f'Hình không đứng yên ở giây {a:g}–{b:g}', False)
    for a, b in v['black']:
        if 0 < a and b < v['n'] - .5 * f: add('Q8', a / f, b / f, f'{b - a} frame đen ở giữa video', f'Không có frame đen ở giây {a / f:.2f}', False)
    for (a0, a), (_, b), (_, c1) in zip(v['shots'], v['shots'][1:], v['shots'][2:]):
        if b - a <= max(1, FLASH * f) and min(a - a0, c1 - b) >= .3 * f and not any(x <= a < y for x, y in v['black']): add('Q8', a / f, b / f, f'{b - a} frame lạ loé lên giữa hai shot', f'Ở giây {a / f:.2f}, chuyển thẳng từ shot trước sang shot sau, không có frame lạ', False)
    return out, m, NA

def compare(old, new, spans=()):
    """So hai video từng frame bằng code. spans: các khoảng giây được phép đổi; rỗng là không biết trước chỗ nào sẽ đổi, khi đó chỉ xét màu chung, thời lượng, khung hình và tiếng. Trả về (các thay đổi ngoài ý muốn, số đo)."""
    a, b = cv2.VideoCapture(old), cv2.VideoCapture(new); fa, fb = a.get(5) or 25, b.get(5) or 25; D, S, H, n, m = [], [], [], 0, 0; bad = []
    free = lambda k: any(x - .1 <= k / fa <= y + .1 for x, y in spans); size = lambda c: (int(c.get(3)), int(c.get(4)))
    if size(a) != size(b): return [f'Khung hình đổi từ {size(a)} sang {size(b)}'], dict(size=[size(a), size(b)])
    w, h = size(a); g = (max(8, w // 16), max(8, h // 16))
    while True:
        (p, x), (q, y) = a.read(), b.read(); n += p; m += q
        if not (p and q): break
        if free(n - 1): continue
        x, y = [cv2.resize(z, g, interpolation=cv2.INTER_AREA).astype(np.float32) for z in (x, y)]; d = np.abs(x - y).mean(2); D.append(float(d.mean())); S.append((y - x).mean((0, 1))); H.append((float(cv2.blur(d, (2, 2)).max()), n - 1))
    n += sum(1 for _ in iter(a.grab, False)); m += sum(1 for _ in iter(b.grab, False))
    if abs(n / fa - m / fb) > .1: bad.append(f'Thời lượng đổi từ {n / fa:.2f} sang {m / fb:.2f} giây')
    drift = float(np.mean(D)) if D else 0; far = [k for v, k in H if v - drift > LOCAL]
    if drift > DRIFT: bad.append(f'Màu hoặc độ sáng của cả video bị đổi, lệch trung bình {drift:.1f} trên 255 ở phần không cần sửa')
    if spans and len(far) >= 3: bad.append(f'Hình ở giây {min(far) / fa:.2f}–{max(far) / fa:.2f} bị đổi dù không nằm trong phần cần sửa')
    ok, c, late = kiem_sua.same_sound(kiem_sua.sound(old), kiem_sua.sound(new))
    if not ok: bad.append('Âm thanh khác bản cũ')
    return bad, dict(frames=[n, m], fps=[fa, fb], drift=round(drift, 2), shift=[round(float(x), 2) for x in np.mean(S, 0)] if S else None, worst=round(max(H)[0], 1) if H else 0, sound=[ok, c, late])

# ---------- đọc lại chữ khi hai lượt chưa thống nhất ----------
def reread(p, items, tag, call):
    """Đọc từng mục ở nhiều giây, không biết chữ đúng và không biết hai lượt trước nói gì. Tách chữ méo (đủ to, đủ nét mà hình chữ hỏng) khỏi chữ mờ, nhỏ, khuất.
    Trả về ({mục: [(giây, chữ hoặc None, tình trạng)]}, các giây đã xem)."""
    F = J.frames(p, 16, (), 16); c = [y for t, x in F for y in (J.T(f'Giây {t}:'), J.jpg(J.shrink(cv2.resize(x, None, fx=1.4, fy=1.4, interpolation=cv2.INTER_CUBIC) if max(x.shape[:2]) < 1200 else x)))]
    ask = [f"- m{k}: {re.sub(re.escape(str(x['expected'])), '…', x['question'], flags=re.I)}" for k, x in enumerate(items, 1)]
    c.append(J.T('Các hình trên là frame của một video, theo thứ tự thời gian. Với từng mục, tìm đúng vật được hỏi ở từng giây rồi chép chữ trên đó.\n' + '\n'.join(ask) + """
Chép đúng nét chữ nhìn thấy, không đoán, không sửa thành chữ quen thuộc.
state: "clear" khi đọc chắc từng ký tự; "broken" khi vùng chữ đủ to và nét nhưng nét chữ hỏng, chồng nhau hoặc không thành ký tự; "blurry" khi quá nhỏ, mờ hoặc nhòe; "partial" khi bị che hoặc bị cắt một phần. Giây nào không có vật đó thì bỏ qua.
Chỉ trả về một khối JSON: {"m1": [{"t": giây, "text": "...", "state": "clear|broken|blurry|partial"}]}"""))
    j = J.ask(c, tag + '#3', call) or {}; T = [t for t, _ in F]
    def rows(L): return sorted({(min(T, key=lambda y: abs(y - t)), J.words(r.get('text')) or None, str(r.get('state')).strip().lower()) for r in J.rows(L) if (t := J.seconds(r.get('t'))) is not None}, key=lambda r: r[0])
    return {x['id']: rows(j.get(f'm{k}')) for k, x in enumerate(items, 1)}, T

def settle(x, r, L, T, v, within=None):
    """Chốt một mục chữ. Sai khi lượt 1 đã thấy sai và lượt đọc lại thấy sai ở ít nhất hai giây, hoặc đúng một giây khi vật chỉ hiện ở giây đó. Đạt khi lượt 1 thấy đạt và mọi chỗ đọc rõ đều đúng.
    within: khi chỉ xét đoạn vừa sửa thì bằng chứng ở giây khác không được tính, vì đó là hình của bản cũ."""
    if within:
        zone = lambda t: any(a <= t <= b for a, b in within); L = [y for y in L if zone(y[0])]
        if r.get('t') is not None and not zone(r['t']): r = dict(r, first='pass', status='unsure')
    bad = [(t, s) for t, s, k in L if k == 'broken' or k == 'clear' and J.level(x['expected'], s or '', x.get('case'), x.get('quote') or '') == 'fail']; good = [t for t, s, k in L if k == 'clear' and J.level(x['expected'], s or '', x.get('case')) == 'pass']; first = r.get('first') or r['status']
    if first == 'fail' and (len(bad) >= 2 or len(bad) == len(L) == 1):
        B = [t for t, _ in bad]; near = lambda t: shot_of(v, t); a, b = near(B[0])[0], near(B[-1])[1]; ok = [t for t in good if a <= t <= b]  # nới ra mép shot, trừ khi trong shot có chỗ đọc đúng
        a = max([a, *(t for t in ok if t < B[0])]); b = min([b, *(t for t in ok if t > B[-1])]); got = list(dict.fromkeys(s for _, s in bad if s))
        return dict(r, status='fail', t=B[0], span=[a, b], evidence='Chữ bị méo hoặc sai' + (', đọc ra ' + ', '.join(f'"{re.sub(chr(10), " ", s)}"' for s in got[:3]) if got else ', không thành ký tự'), reread=L)
    return dict(r, status='pass', evidence='Lượt đọc lại: đúng ở mọi giây đọc rõ', reread=L) if first == 'pass' and good and not bad else dict(r, reread=L)

# ---------- gộp ----------
def merge(items, P, must):
    """P: {mã đoạn: (giây bắt đầu, kết quả từng mục)}. Một đoạn sai là cả video sai; có đoạn đạt, các đoạn khác không có chi tiết đó là đạt."""
    out = {}
    for x in items:
        L = [(k, t0, R[x['id']]) for k, (t0, R) in P.items() if x['id'] in R]; S = [r['status'] for *_, r in L]; s = next((k for k in ('fail', 'unsure', 'pass') if k in S), 'na'); bad = sorted([(t0, r) for _, t0, r in L if r['status'] == s], key=lambda y: y[1].get('first') != 'fail')  # chưa chắc ở nhiều đoạn: đưa đoạn mà lượt 1 thấy sai lên trước
        if not L: out[x['id']] = dict(id=x['id'], status='unsure', evidence='Chưa kiểm được mục này', t=None, box=None, parts={}); continue
        t0, r = bad[0]; t = None if r.get('t') is None else round(t0 + r['t'], 2); r = dict(r, t=t if t is not None or t0 is None else round(t0, 2), **({'span': [round(t0 + y, 2) for y in r['span']]} if r.get('span') and t0 is not None else {}), parts={str(k): dict(status=q['status'], evidence=q.get('evidence'), t=q.get('t'), box=q.get('box'), **{y: q[y] for y in ('span', 'first', 'reread') if q.get(y)}) for k, _, q in L})
        if s in ('fail', 'unsure') and len(bad) > 1: r['evidence'] = '; '.join(dict.fromkeys(str(q.get('evidence')) for _, q in bad))
        if s == 'na' and (x['id'] in must if must is not None else x.get('must')): r.update(status='fail', t=None, evidence=f"Không thấy trong cả video dù phải có: {x['expected']}")
        out[x['id']] = r
    return out

def shot_of(v, t):
    f = v['fps']; a, b = next(((a, b) for a, b in v['shots'] if a / f <= t + 1e-6 < b / f), v['shots'][-1]); return [round(a / f, 2), round(b / f, 2)]

def check(file, items, kind='video', scan_all=True, compare_to=None, fix=(), tag='', call=None, parents=(), must=None, aspect=None, tech=None, spans=(), prior=None, again=(), only=None):
    """Cùng dạng kết quả với judge.check_full, thêm measures, not_assessed, compared. spans, prior, again: khoảng giây vừa sửa, kết quả bản cũ, mã các mục vừa sửa. only: chỉ chấm các phần này ('0', '1'..., 'x'), dùng khi lần trước có phần chưa chấm được."""
    call = call or J.O.send; items = [dict(x) for x in items]; v = scan(file); T = tempfile.mkdtemp(); f = v['fps']; doubt, found, side, cmp, lost = [], [], None, None, []
    try:
        base = scan(compare_to) if compare_to else v; parts = dict(enumerate(split(base))) if base['n'] == v['n'] else dict(enumerate(split(v)))
        if compare_to: L, cmp = compare(compare_to, file, spans); side = '; '.join(L) or None
        reuse = only is not None or bool(compare_to and prior and spans and not side and base['n'] == v['n'])  # code xác nhận phần còn lại không đổi thì dùng lại kết quả cũ
        todo = {k: p for k, p in parts.items() if str(k) in only} if only is not None else {k: p for k, p in parts.items() if not reuse or any(p[0] / f < y and x < p[1] / f for x, y in spans)}
        W, N = [x for x in items if whole(x)], [x for x in items if not whole(x)]; new = [dict(id=f'same_{i}', kind='look', question=q, expected=e, code=c, applies='all') for i, (c, _, q, e) in enumerate(SAME) if not any(x['question'] == q for x in items)] if scan_all and not compare_to and len(v['shots']) > 1 else []
        cross = [dict(x, applies='all', kind='look' if x['kind'] == 'action' else x['kind'], question=x['question'] + ' (Ảnh này ghép các shot của một video theo thứ tự thời gian, mỗi ô có ghi giây.)') for x in W + new if (only is None or 'x' in only) and not x.get('measured') and not (reuse and only is None and x['id'] not in again and (prior.get(x['id'], {}).get('status') == 'pass' or (z := prior.get(x['id'], {}).get('span')) and not any(z[0] < b and a < z[1] for a, b in spans)))]  # mục đang sai có thể đã hết nhờ bản sửa, nên hỏi lại
        def seg(k, a, b):
            p = cut(file, a, b, f'{T}/{k}.mp4'); o = cut(compare_to, a, b, f'{T}/{k}_cu.mp4') if compare_to and base['n'] == v['n'] else None
            r = J.check_full(p, [dict(x, question=x['question'] + EXCERPT) for x in N], 'video', scan_all, o, fix, f'{tag}_{k + 1}', call, parents=parents, must=[]); D = [x for x in N if x.get('kind') == 'text' and r['results'][x['id']]['status'] == 'unsure']
            if D:
                try: L, S = reread(p, D, f'{tag}_{k + 1}', call); w = scan(p); r['results'].update({x['id']: settle(x, r['results'][x['id']], L[x['id']], S, w, [[p0 - a / f for p0 in z] for z in spans] if compare_to and x['id'] in again else None) for x in D})
                except J.JudgeError: pass  # không đọc lại được thì vẫn là chưa chắc
            return r
        def tie(): return J.check_full(board(file, v, f'{T}/x.png'), cross, 'image', False, None, (), f'{tag}_x', call, parents=parents, must=must if must is not None else [x['id'] for x in W if x.get('must')])
        with ThreadPoolExecutor(len(todo) + 2) as pool:
            Q = {k: pool.submit(seg, k, *p) for k, p in todo.items()}; Q.update(dict(x=pool.submit(tie)) if cross else {}); tq = pool.submit(technical, file, v, tech, aspect); R = {}
            for k, q in Q.items():
                try: R[k] = q.result()
                except J.JudgeError as e: lost.append(str(k)); doubt.append(dict(code=None, part=str(k), evidence=f"Chưa kiểm được {'phần so các shot' if k == 'x' else f'đoạn {parts[k][0] / f:.1f}–{parts[k][1] / f:.1f} giây'}", why=str(e)[:200], t=None, box=None))
            if Q and not R: raise J.JudgeError(doubt[0]['why'])
            tec, m, NA = tq.result()
        P = {k: (parts[k][0] / f if k != 'x' else None, r['results']) for k, r in R.items()}
        for k in [*parts, 'x']:  # phần không chấm lại: lấy kết quả của bản cũ
            old = {c: dict(r['parts'][str(k)], id=c) for c, r in (prior or {}).items() if str(k) in (r.get('parts') or {}) and any(x['id'] == c for x in items)} if reuse else {}
            if k == 'x' and k in P: old = {c: r for c, r in old.items() if c not in P['x'][1]}; P['x'] = (None, {**old, **P['x'][1]})
            elif k not in P and old: P[k] = (parts[k][0] / f if k != 'x' else None, old)
        res = merge([x for x in items if not x.get('measured') and not (x.get('ambiguous') and x.get('code') in ('Q7', 'Q8', 'Q9') and whole(x))], P, must)
        for x in items:  # lỗi code đo ở bản trước: đo lại, không hỏi AI
            if x['id'] not in res: y = next((y for y in tec if y['question'] == x['question']), None); res[x['id']] = dict(id=x['id'], status='fail' if y else 'pass', evidence=y['evidence'] if y else 'Code đo lại: đạt', t=y and y['t'], span=y and y['span'], box=None)
        for r in res.values():
            if r['status'] in ('fail', 'unsure') and r.get('t') is not None and not r.get('span'): r['span'] = shot_of(v, r['t'])
        seen = set(); old = {x['question'] for x in items}; edge = lambda t: any(a / f - .15 <= t <= b / f + .15 and (b - a) <= f and (a == 0 or b == v['n']) for a, b in v['black'])
        for k, r in R.items():
            t0 = parts[k][0] / f if k != 'x' else None; go = lambda d: dict(d, t=round(t0 + (d.get('t') or 0), 2) if t0 is not None else None, part=str(k)); near = lambda d: dict(d, span=shot_of(v, d['t']) if d['t'] is not None else None)
            doubt += [near(go(d)) for d in r['doubt'] if d.get('code') != 'side']
            for d in r['found']:
                if d['code'].startswith('Q8') and t0 is not None and edge(t0 + (d.get('t') or 0)): doubt.append(near(go(dict(code='Q8', evidence=d['evidence'], why='màn đen ngắn ở đầu hoặc cuối video là cách mở, kết bình thường', box=None, t=d.get('t'), minor=True)))); continue
                key = (d['code'], J.norm(d['evidence']))
                if key not in seen: seen.add(key); d = near(go(d)); found.append(dict(d, parts={str(k): dict(status='fail', evidence=d['evidence'], t=None if d['t'] is None else round(d['t'] - t0, 2), box=d.get('box'))}))
            if r['side'] and not side: side = r['side']
            elif any(d.get('code') == 'side' for d in r['doubt']): doubt += [near(go(d)) for d in r['doubt'] if d.get('code') == 'side']
        given = ' '.join(str(p.get('use') or '') for p in parents).lower()  # ảnh gốc chỉ phân xử được đúng thứ nó làm nguồn
        for x in new:
            what = next(y[1] for y in SAME if y[2] == x['question']); r = P.get('x', (0, {}))[1].get(x['id'])
            if r and r['status'] == 'fail': found.append(dict(question=x['question'], expected=x['expected'], evidence=r['evidence'] or r.get('seen'), code=x['code'], t=None, box=None, whole=True, parts=dict(x=dict(status='fail', evidence=r['evidence'], t=None, box=None)), **({} if what in given else dict(ambiguous=True))))  # không có ảnh gốc thì không biết bản nào đúng: hỏi
            elif r and r['status'] == 'unsure': doubt.append(dict(code='Q5', evidence=r['evidence'], why='không đủ rõ để so, chưa lượt nào thấy lỗi', t=None, box=None, minor=True) if r.get('first') == 'unsure' else dict(code=x['code'] if what in given else 'Q5', evidence=r['evidence'], why='chưa chắc các shot có khớp nhau không', t=None, box=None))
        tie_ = [x for x in found if x.get('ambiguous') and 'x' in (x.get('parts') or {})]  # nhiều điểm lệch giữa các shot mà không biết bản nào đúng: hỏi một câu
        if len(tie_) > 1: found = [x for x in found if x not in tie_] + [dict(tie_[0], question='Các shot chưa khớp nhau. Có cần thống nhất không, và theo bản nào?', expected='; '.join(dict.fromkeys(x['expected'] for x in tie_)), evidence=' '.join(dict.fromkeys(x['evidence'].rstrip('.') + '.' for x in tie_)))]
        for x in tec if scan_all else ():
            if x['question'] in old: continue
            if x['code'] == 'Q8' and x['span'][1] - x['span'][0] <= FLASH + .01: doubt.append(dict(code='Q8', evidence=x['evidence'], why='quá ngắn để hỏi user', t=x['t'], span=x['span'], box=None, minor=True, measured=True, question=x['question'], expected=x['expected']))
            else: found.append(x)
        return dict(results=res, found=found, side=side, doubt=doubt, timing=[dict(t, part=str(k)) for k, r in R.items() for t in r['timing']], measures=m, not_assessed=NA, compared=cmp, parts=[[round(a / f, 2), round(b / f, 2)] for a, b in parts.values()], judged=[str(k) for k in R], missing=lost)
    finally: shutil.rmtree(T, ignore_errors=True)

def coverage(items, parents=(), tech=None):
    """29 tiêu chí của Challenge 3: cái nào được kiểm, cái nào chưa và vì sao. Chưa kiểm không bao giờ tính là đạt."""
    tech = tech or {}; R = evaluate.rules(); ai = {c.split('-')[0] for c in J.SCAN['video'].split()}; KIND = dict(text='BR3', count='BR1', color='BR1', look='BR1', action='BR4'); mine = {(x.get('code') or KIND.get(x.get('kind'), 'BR1')).split('-')[0] for x in items}; code = {'Q7', 'Q8', 'CP5', 'CP3'}
    why = dict(BR5='brief chưa ghi thời lượng', Q9='brief chưa ghi yêu cầu về tiếng', BC2='chưa có ảnh gốc để so', BC3='chưa có mã màu trong guidelines', BC4='chưa có font trong brand assets', CP4='hồ sơ nền tảng chưa có số đo', BR6='bộ kiểm chưa nghe tiếng', BC7='bộ kiểm chưa nghe tiếng', Q10='bộ kiểm chưa nghe tiếng')
    def one(c): return 'code' if c in code or c == 'BR5' and tech.get('duration') or c == 'Q9' and (tech.get('audio_required') or tech.get('lufs')) else 'AI' if c in ai or c == 'BC2' and parents else 'brief' if c in mine else 'chưa kiểm: ' + why.get(c, 'cần người xem' if c in evaluate.HUMAN | {'Q6'} else 'brief không có yêu cầu này')
    return {c: one(c) for c in R}

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); v = scan(sys.argv[1]); f = v['fps']; F, m, _ = technical(sys.argv[1], v)
    print('Shot:', [f'{a / f:.2f}–{b / f:.2f}' for a, b in v['shots']]); print('Đoạn:', [f'{a / f:.2f}–{b / f:.2f}' for a, b in split(v)]); print('Code thấy:', [(x['code'], x['span'], x['evidence']) for x in F]); print({k: m[k] for k in ('width', 'height', 'duration_s', 'has_audio', 'lufs', 'max_flashes_per_s', 'frozen') if k in m})
