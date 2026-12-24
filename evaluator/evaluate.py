"""Bộ kiểm video thương hiệu do AI tạo.

  python evaluate.py run <mã> <video> <brief.json> [nền tảng hoặc -] [opus | gemini-3.8-flash]   # một lệnh: đo, hai phiên AI chấm, ra phiếu

Từng bước:
  python evaluate.py prepare <mã> <video> <brief.json> [nền tảng]   # code đo, cắt ảnh, viết đề bài cho AI chấm
  (một phiên AI mới đọc runs/<mã>/prompt.md rồi ghi runs/<mã>/judge_1.json; phiên thứ hai ghi judge_2.json)
  python evaluate.py decide <mã>                                    # code áp luật, ra kết luận và phiếu

Luật chỉ nằm ở ../docs/scoring-rules.md. AI không được tự ra kết luận."""
import sys, os, re, json, glob, shutil, subprocess, tempfile, time, base64, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
CODE_ONLY, HUMAN = {'BR5', 'CP3', 'CP5'}, {'Q3', 'Q6', 'Q10', 'BC8'}
HEAR = {'BR6', 'BC7', 'Q9'}  # AI không nghe được, người trả lời trong lượt xem có tiếng
rd = lambda p: open(p, encoding='utf-8').read()
def dump(o, p): json.dump(o, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
norm = lambda s: re.sub(r'\W+', ' ', str(s).lower()).strip()

def rules():
    t = rd(f'{ROOT}/docs/scoring-rules.md')
    R = {m[1]: dict(name=m[2].strip(), level='block' if 'Chặn' in m[3] else 'must' if 'bắt buộc' in m[3] else 'warn', report=m[4].strip(), skip=m[5].strip())
         for m in re.finditer(r'^\| ((?:BR|BC|Q|CP)\d+) ([^|]*)\| ([^|]+) \| ([^|]+) \| ([^|]+) \|$', t, re.M)}
    assert len(R) == 29, len(R)
    return R

def sheets(video, out, name, cuts, fps):
    import cv2, numpy as np
    cap = cv2.VideoCapture(video); W, H = cap.get(3), cap.get(4); w = 500 if W >= H else 300; cols = 5 if W >= H else 7; rows = 5 if W >= H else 3
    step = max(1, round(fps * .5)); want = {c: [round(c * fps) + k for k in (-4, -2, 0, 2, 4, 6)] for c in cuts[:24]}; near = {i for v in want.values() for i in v}
    keep, half, i = {}, [], 0
    while True:
        ok, f = cap.read()
        if not ok: break
        if i % step == 0 or i in near:
            g = cv2.copyMakeBorder(cv2.resize(f, (w, round(w * H / W)), interpolation=cv2.INTER_AREA), 20, 0, 0, 0, cv2.BORDER_CONSTANT)
            cv2.putText(g, f'{i / fps:.2f}s', (4, 15), 0, .5, (255, 255, 255), 1)
            if i % step == 0: half.append(g)
            if i in near: keep[i] = g
        i += 1
    def write(fr, cols, rows, tag):
        for p in range(0, len(fr), cols * rows):
            g = fr[p:p + cols * rows]; g += [np.zeros_like(g[0])] * (-len(g) % cols)
            cv2.imwrite(f'{out}/{tag}_{p // (cols * rows) + 1}.jpg', np.vstack([np.hstack(g[k:k + cols]) for k in range(0, len(g), cols)]), [1, 88])
    write(half, cols, rows, 'frames')
    z = np.zeros_like(half[0]); cut = [keep.get(k, z) for c in want for k in want[c]]
    if cut: write(cut, 6, 6 if W >= H else 4, 'cuts')

def code_checks(m, brief, prof):
    F, NA = [], []
    def add(code, level, s, e, ev, basis, q): F.append(dict(code=code, level=level, start=s, end=e, evidence=ev, basis=basis, question=q, by='code'))
    D = m['duration_s']; d = brief.get('duration')
    if not d: NA.append(('BR5', 'Brief không ghi thời lượng'))
    elif d.get('hard') and D > d['value'] + .1: add('BR5', 'block', 0, D, f'Dài {D} giây', f"Brief ghi tối đa {d['value']} giây", 'Cắt ngắn lại')
    elif not d.get('hard') and abs(D - d['value']) > .5: add('BR5', 'warn', 0, D, f'Dài {D} giây', f"Brief mong muốn {d['value']} giây", 'Lệch như vậy có chấp nhận được không?')
    def ratio(s): a, b = s.split(':'); return float(a) / float(b)
    if brief.get('aspect_ratio') and abs(m['ratio'] / ratio(brief['aspect_ratio']) - 1) > .03: add('CP3', 'warn', 0, D, f"Khung {m['width']}×{m['height']}", f"Brief ghi {brief['aspect_ratio']}", 'Aspect ratio có ổn không?')
    if not prof: NA.append(('CP3', 'Chưa chọn nền tảng, mới so với brief')); NA.append(('CP4', 'Chưa chọn nền tảng'))
    else:
        def rule(key, bad, ev):
            x = prof.get(key) or {}
            if x.get('value') is None or x.get('level') == 'unverified': return
            if bad(x['value']): add('CP3', 'block' if x['level'] == 'required' else 'warn', 0, D, ev, f"{prof['label']}: {key} = {json.dumps(x['value'], ensure_ascii=False)}", 'Xuất lại đúng thông số')
        size = f"{m['width']}×{m['height']}"; near = lambda r: abs(m['ratio'] / ratio(r) - 1) <= .03
        rule('aspect_ratios_accepted', lambda v: not any(map(near, v)), size); rule('aspect_ratio_preferred', lambda v: not near(v), size)
        rule('min_resolution', lambda v: any(near(r) and (m['width'] < x[0] or m['height'] < x[1]) for r, x in v.items()), size)
        rule('min_width_px', lambda v: m['width'] < (v if isinstance(v, (int, float)) else v['under_30s'] if D < 30 else v['from_30s']), size)
        rule('min_height_px', lambda v: m['height'] < v, size); rule('max_size_mb', lambda v: m['size_mb'] > v, f"{m['size_mb']} MB")
        rule('min_bitrate_kbps', lambda v: m['bitrate_kbps'] < v, f"{m['bitrate_kbps']} kbps"); rule('max_duration_s', lambda v: D > v, f'{D} giây')
        rule('formats', lambda v: m['format'] not in v, m['format'])
    if m['max_flashes_per_s'] > 3: add('CP5', 'block', 0, D, f"{m['max_flashes_per_s']} lần nhấp nháy trong một giây", 'Quá 3 lần mỗi giây', 'Giảm nhấp nháy')
    if not m['has_audio']:
        if brief.get('audio_required'): add('Q9', 'block', 0, D, 'Không có tiếng', 'Brief yêu cầu có tiếng', 'Ghép lại âm thanh')
    else:
        for s, e in m.get('silent', []):
            if e - s >= 2 and e < D - .3: add('Q9', 'warn', s, e, f'Im lặng {e - s:.1f} giây ở giữa', 'Im lặng từ 2 giây', 'Có cố ý không?')
        if brief.get('lufs') and m.get('lufs') is not None and abs(m['lufs'] - brief['lufs']) > 1: add('Q9', 'warn', 0, D, f"Âm lượng {m['lufs']} LUFS", f"Brief ghi {brief['lufs']} LUFS", 'Tiếng có bị nhỏ hoặc to quá không?')
    return F, NA

def prepare(cid, video, briefp, plat=None):
    from measure import check
    out = f'{HERE}/runs/{cid}'; os.makedirs(out, exist_ok=True); brief = json.loads(rd(briefp)); R = rules()
    prof = json.loads(rd(f'{ROOT}/platform_profiles.json'))[plat] if plat else None
    vid = f'{out}/video' + os.path.splitext(video)[1].lower(); shutil.copyfile(video, vid)
    m = check(vid, f'{out}/_m'); m['format'] = vid.rsplit('.', 1)[1]; m.pop('name'); shutil.rmtree(f'{out}/_m')
    for f in glob.glob(f'{out}/frames_*.jpg') + glob.glob(f'{out}/cuts_*.jpg'): os.remove(f)
    sheets(vid, out, cid, m['cuts'], m['fps']); F, NA = code_checks(m, brief, prof)
    dump(dict(video=os.path.abspath(video), platform=plat, brief=brief, measures=m, code_findings=F, not_assessed=NA), f'{out}/case.json')
    ai = {c: r for c, r in R.items() if c not in CODE_ONLY | HUMAN}
    tb = '\n'.join(f"| {c} | {r['name']} | {r['report']} | {r['skip']} |" for c, r in ai.items())
    gen = re.search(r'## Luật chung\n(.*?)\n## ', rd(f'{ROOT}/docs/scoring-rules.md'), re.S)[1]
    imgs = '\n'.join(f'- {out}/{os.path.basename(p)}'.replace('\\', '/') for p in sorted(glob.glob(f'{out}/frames_*.jpg'), key=lambda p: int(re.findall(r'\d+', p)[-1])) + sorted(glob.glob(f'{out}/cuts_*.jpg'), key=lambda p: int(re.findall(r'\d+', p)[-1])))
    keep = {k: m[k] for k in ('width', 'height', 'fps', 'duration_s', 'has_audio', 'frozen', 'cuts')}
    open(f'{out}/prompt.md', 'w', encoding='utf-8').write(f'''# Chấm một video

Bạn là người kiểm video trước khi đăng. Chỉ dùng các file nêu dưới đây, không mở file nào khác trong máy, không tìm trên mạng. Không ai cho bạn biết video tốt hay xấu.

## Brief
```json
{json.dumps(brief, ensure_ascii=False, indent=1)}
```

## Số đo từ code
```json
{json.dumps(keep, ensure_ascii=False)}
```
`frozen` là các đoạn hình đứng từ 1 giây, `cuts` là các cut (giây).

## Hình ảnh
Xem HẾT các ảnh sau. `frames_*` là ảnh cắt mỗi 0,5 giây, `cuts_*` mỗi hàng là 6 frame liên tiếp quanh một cut.
{imgs}

Trước khi báo, phải phóng to chỗ nghi ngờ ở nhiều mốc giây:
`python "{HERE}/zoom.py" "{vid}" "{out}/z_<tên>.jpg" 3.0,3.2,3.4 0.2 0.1 0.8 0.9` (4 số cuối là vùng cắt, có thể bỏ)

## Luật chung
{gen}

## Tiêu chí
| Mã | Tên | Báo khi | Không báo khi |
|---|---|---|---|
{tb}

Bạn không nghe được tiếng, nên bỏ qua phần âm thanh của các tiêu chí. Âm lượng, thời lượng, thông số và nhấp nháy đã có code chấm.

## Kết quả
Ghi đúng một file JSON theo đường dẫn được giao:
```json
{{"intent": "một câu: phim định làm gì, nhại hay bắt trend gì",
 "texts": [{{"start": 0.0, "end": 0.0, "text": "chữ chèn trên màn hình, chép nguyên văn"}}],
 "findings": [{{"code": "Q1", "start": 0.0, "end": 0.0, "evidence": "thấy gì, ở đâu trong khung",
   "basis_type": "brief | measurement | defect | regulation", "basis": "nếu là brief thì chép NGUYÊN VĂN một đoạn trong brief; loại khác thì ghi số đo, hỏng hóc hoặc quy định cụ thể",
   "sure": true, "question": "câu hỏi để người xem trả lời", "suspected_step": "brief | prompt | reference | render | typography | dựng"}}],
 "not_assessed": [{{"code": "BC2", "reason": "thiếu gì để đối chiếu"}}]}}
```
`sure` là true chỉ khi bạn đã phóng to và chắc chắn. Không có gì đáng báo thì để `findings` rỗng.
''')
    print(cid, m['duration_s'], 'giây;', len(F), 'phát hiện từ code;', len(imgs.split('\n')), 'ảnh')

def decide(cid):
    out = f'{HERE}/runs/{cid}'; C = json.loads(rd(f'{out}/case.json')); R = rules(); D = C['measures']['duration_s']; bt = norm(json.dumps(C['brief'], ensure_ascii=False))
    judges = [json.loads(rd(p)) for p in sorted(glob.glob(f'{out}/judge_*.json'))]; assert judges, 'chưa có judge_1.json'
    keep, drop = [], []
    for n, j in enumerate(judges, 1):
        for f in j['findings']:
            f = dict(f, by=f'AI {n}'); why = None
            if f['code'] not in R or f['code'] in CODE_ONLY | HUMAN: why = 'mã không thuộc phần AI chấm'
            elif not (0 <= f['start'] <= f['end'] <= D + .5): why = 'giây nằm ngoài video'
            elif not f.get('basis', '').strip(): why = 'không nêu căn cứ'
            elif f['basis_type'] == 'brief' and norm(f['basis']) not in bt: why = 'câu trích không có trong brief'
            if why: drop.append(dict(f, dropped=why)); continue
            # cùng mã và đoạn giây phải chồng lên nhau thật; nhiều ứng viên thì lấy đoạn trùng nhiều nhất
            iou = lambda k: (min(f['end'], k['end']) - max(f['start'], k['start']) + .01) / (max(f['end'], k['end']) - min(f['start'], k['start']) + .01)
            same = max((k for k in keep if k['code'] == f['code'] and f['by'] not in k['judges'] and iou(k) > 0), key=iou, default=None)
            if same: same['judges'].append(f['by']); same['sure'] = same['sure'] and f['sure']
            else: keep.append(dict(f, judges=[f['by']]))
    for k in keep:  # chỉ chặn khi hai phiên chấm độc lập cùng báo và cùng chắc
        lv = R[k['code']]['level']; k['level'] = 'block' if lv == 'block' and k['sure'] and len(k['judges']) >= 2 else 'must' if lv in ('block', 'must') else 'warn'
    A = C['code_findings'] + keep; A.sort(key=lambda f: ({'block': 0, 'must': 1, 'warn': 2}[f['level']], f['start']))
    for i, f in enumerate(A, 1): f['id'] = i
    hp = f'{out}/human.json'; Hm = json.loads(rd(hp)) if os.path.exists(hp) else {}  # {"viewed": true, "1": "lỗi" | "bỏ qua" | "ổn"}
    done = lambda f: Hm.get(str(f['id'])) in (('lỗi', 'ổn') if f['level'] == 'must' else ('lỗi', 'ổn', 'bỏ qua'))
    NA = {c: r for c, r in C['not_assessed']}
    for j in judges: NA.update({x['code']: x['reason'] for x in j.get('not_assessed', []) if x['code'] in R and x['code'] not in CODE_ONLY | HUMAN | HEAR})
    bad = [f for f in A if f['level'] == 'block' or Hm.get(str(f['id'])) == 'lỗi']
    v = 'Not ready' if bad else 'Publish-ready (đề xuất)' if all(map(done, A)) and Hm.get('viewed') and all(Hm.get(c) == 'ổn' for c in NA) else 'Needs review'
    dump(dict(case=cid, verdict=v, judges=len(judges), findings=A, dropped=drop, not_assessed=NA), f'{out}/result.json')
    L = {'block': 'Chặn', 'must': 'Cảnh báo, bắt buộc xác nhận', 'warn': 'Cảnh báo'}
    md = f"# {cid}: {v}\n\nSố phiên AI chấm: {len(judges)}. Ý đồ AI hiểu: {judges[0]['intent']}\n\n| # | Giây | Tiêu chí | Mức | Thấy gì | Căn cứ | Ai báo | Người chốt |\n|---|---|---|---|---|---|---|---|\n"
    esc = lambda s: str(s).replace('|', '/').replace('\n', ' ')
    md += ''.join(f"| {f['id']} | {f['start']}–{f['end']} | {f['code']} {R[f['code']]['name']} | {L[f['level']]} | {esc(f['evidence'])} | {esc(f['basis'])} | {', '.join(f.get('judges', ['code']))} | {Hm.get(str(f['id']), '')} |\n" for f in A)
    md += '\n**Người xem một lượt có tiếng để trả lời:** Q3 thẩm mỹ, Q6 chuyển động, Q10 tiếng khớp hình, BC8 tone of voice, và nếu có lời đọc: BR6 đúng lời, BC7 đọc đúng tên brand, Q9 tiếng rõ.\n'
    if NA: md += '\n**Chưa chấm được:**\n' + ''.join(f'- {c} {R[c]["name"]}: {esc(r)}\n' for c, r in sorted(NA.items()))
    if drop: md += '\n**Bị code loại:**\n' + ''.join(f"- {f['code']} ({f['by']}): {f['dropped']}. {esc(f['evidence'])}\n" for f in drop)
    open(f'{out}/phieu.md', 'w', encoding='utf-8').write(md); print(cid, '|', v, '|', [(f['code'], f['level'], f['start']) for f in A], '| loại', len(drop))

def api_key():
    k = os.environ.get('GEMINI_API_KEY')
    if not k and os.name == 'nt':
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment') as h: k = winreg.QueryValueEx(h, 'GEMINI_API_KEY')[0]
        except OSError: pass
    if not k: raise SystemExit('Chưa có GEMINI_API_KEY trong biến môi trường')
    return k.strip()

def gemini_text(r):
    return ''.join(c.get('text', '') for s in r.get('steps', []) if s.get('type') == 'model_output' for c in s.get('content', []) if c.get('type') == 'text')

def gemini_prompt(t):
    """Cùng brief, luật và mẫu kết quả với Claude; chỉ khác là xem và nghe thẳng video."""
    a, b = t.index('## Hình ảnh'), t.index('## Luật chung')
    t = t[:a] + '## Video\nXem và nghe hết video đính kèm. Kiểm từng chỗ nghi ngờ ở nhiều mốc giây trước khi báo. Ghi giây theo số thập phân tính từ đầu video (ví dụ 72.5), không ghi dạng phút:giây.\n\n' + t[b:]
    for x, y in (('Chỉ dùng các file nêu dưới đây, không mở file nào khác trong máy, không tìm trên mạng. ', ''),
                 ('Bạn không nghe được tiếng, nên bỏ qua phần âm thanh của các tiêu chí. Âm lượng,', 'Có tiếng thì chấm cả phần âm thanh của các tiêu chí. Âm lượng,'),
                 ('Ghi đúng một file JSON theo đường dẫn được giao:', 'Trả về đúng một khối JSON theo mẫu này:'),
                 ('đã phóng to và chắc chắn', 'đã xem kỹ nhiều mốc giây và chắc chắn')):
        assert t.count(x) == 1, x; t = t.replace(x, y)
    return t

def judge_gemini(cid, n, model, fps=5):
    out = f'{HERE}/runs/{cid}'; vid = glob.glob(f'{out}/video.*')[0]
    body = dict(model=model, store=False, response_format=dict(type='text', mime_type='application/json'), input=[
        dict(type='video', data=base64.b64encode(open(vid, 'rb').read()).decode(), mime_type='video/mp4', processing=dict(type='static', fps=fps)),
        dict(type='text', text=gemini_prompt(rd(f'{out}/prompt.md')))])
    q = urllib.request.Request('https://generativelanguage.googleapis.com/v1/interactions', json.dumps(body).encode(), {'x-goog-api-key': api_key(), 'Content-Type': 'application/json'})
    t0 = time.time()
    for k in range(4):
        try: r = json.loads(urllib.request.urlopen(q, timeout=400).read()); break
        except urllib.error.HTTPError as e:
            m = e.read().decode(errors='replace')[:600]
            if e.code not in (429, 500, 503) or k == 3: raise SystemExit(f'Gemini lỗi {e.code}: {m}')
            print(f'{cid} phiên {n}: lỗi {e.code}, thử lại', flush=True); time.sleep(15 * (k + 1))
    a = gemini_text(r); j = json.loads(a[a.index('{'):a.rindex('}') + 1]); assert isinstance(j['findings'], list)
    j['_run'] = dict(models=[model], fps=fps, seconds=round(time.time() - t0), usage=r.get('usage'))
    dump(j, f'{out}/judge_{n}.json'); print(f'{cid} phiên {n}:', len(j['findings']), 'phát hiện;', j['_run'], flush=True)

def judge(cid, n, model='opus'):
    """Một phiên Claude CLI mới, trong thư mục tạm chỉ có video, ảnh, đề bài và công cụ phóng to."""
    if model.startswith('gemini'): return judge_gemini(cid, n, model)
    out = f'{HERE}/runs/{cid}'; dst = f'{out}/judge_{n}.json'
    with tempfile.TemporaryDirectory(prefix='cham_', ignore_cleanup_errors=True) as tmp:
        for p in glob.glob(f'{out}/frames_*.jpg') + glob.glob(f'{out}/cuts_*.jpg') + glob.glob(f'{out}/video.*') + [f'{HERE}/zoom.py']: shutil.copy(p, tmp)
        t = rd(f'{out}/prompt.md').replace(f'"{HERE}/zoom.py"', 'zoom.py').replace(out + '/', '').replace(out.replace('\\', '/') + '/', '')
        t = t.replace('Ghi đúng một file JSON theo đường dẫn được giao:', 'Câu trả lời cuối cùng chỉ gồm đúng một khối JSON theo mẫu này, không ghi file:')
        env = {k: v for k, v in os.environ.items() if not k.startswith(('CLAUDE', 'ANTHROPIC'))}  # dùng đăng nhập của CLI
        cmd = [shutil.which('claude'), '-p', '--model', model, '--tools', 'Read,Bash', '--allowedTools', 'Read(./**)', 'Bash(python zoom.py:*)', '--strict-mcp-config', '--setting-sources', '', '--disable-slash-commands', '--no-session-persistence', '--output-format', 'json']
        q = subprocess.run(cmd, input=t, cwd=tmp, env=env, capture_output=True, text=True, encoding='utf-8', timeout=900)
    try: r = json.loads(q.stdout)
    except ValueError: raise SystemExit(f'CLI lỗi: {(q.stdout + q.stderr)[:500]}')
    if r.get('is_error'): raise SystemExit(f"CLI lỗi: {r.get('result')}")
    a = r['result']; j = json.loads(a[a.index('{'):a.rindex('}') + 1]); assert isinstance(j['findings'], list)
    j['_run'] = dict(models=list(r.get('modelUsage', {})), seconds=round(r['duration_ms'] / 1000), turns=r['num_turns'], denied=len(r.get('permission_denials', [])))
    dump(j, dst); print(f'phiên {n}:', len(j['findings']), 'phát hiện;', j['_run'], flush=True)

def run(cid, video, briefp, plat='-', model='opus'):
    if model.startswith('gemini'): api_key()
    prepare(cid, video, briefp, None if plat == '-' else plat)
    for p in glob.glob(f'{HERE}/runs/{cid}/judge_*.json') + glob.glob(f'{HERE}/runs/{cid}/human.json'): os.remove(p)
    with ThreadPoolExecutor(2) as ex: list(ex.map(lambda n: judge(cid, n, model), (1, 2)))
    decide(cid)

if __name__ == '__main__': sys.stdout.reconfigure(encoding='utf-8'); {'prepare': prepare, 'decide': decide, 'judge': judge, 'run': run}[sys.argv[1]](*sys.argv[2:])
