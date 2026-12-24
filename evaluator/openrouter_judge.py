"""Chấm video bằng model nhận thẳng video, qua OpenRouter. Cùng tiêu chí và luật với evaluate.py.
python openrouter_judge.py <gói: nhanh | tieu-chuan> <tên trong runs/> [lần]
python openrouter_judge.py xem-lai <tên trong runs/>      Gemini Helium xác nhận hoặc bác từng cảnh báo của gói tiêu chuẩn, lần 1
Key đọc từ OPENROUTER_API_KEY. Tổng tiền ghi ở runs/_chi_tieu.json, sắp vượt MAX_USD thì dừng."""
import base64, glob, json, os, re, sys, threading, time, urllib.error, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); URL = 'https://openrouter.ai/api/v1/chat/completions'; LEDGER = HERE + '/runs/_chi_tieu.json'
MAX_USD, MAX_OUT = float(os.environ.get('MAX_USD', '0.48')), 10000
# model, giá trần USD mỗi 1M token vào / ra, hạng giá
TIER = {'nhanh': ('qwen/qwen4-35b-a3b', .06, .36, None), 'tieu-chuan': ('qwen/qwen3.8-omni-flash', .15, .47, None), 'xem-lai': ('google/gemini-helium', .75, 3.75, 'flex')}
LOCK = threading.Lock(); PENDING = [0.0]
spent = lambda: sum(x['usd'] for x in json.load(open(LEDGER, encoding='utf-8'))) if os.path.exists(LEDGER) else 0.0
data = lambda p, t: f'data:{t};base64,' + base64.b64encode(open(p, 'rb').read()).decode()

def build(d, hear):
    t = open(d + '/prompt.md', encoding='utf-8').read(); P = sorted(glob.glob(d + '/frames_*.jpg')) + sorted(glob.glob(d + '/cuts_*.jpg')); V = glob.glob(d + '/video.mp4')[0]
    t, a = re.subn(r'Trước khi báo, phải phóng to[^\n]*\n`python [^\n]*', 'Bạn nhận cả video và các ảnh cắt có ghi giây. Trước khi báo, so chỗ nghi ngờ ở nhiều mốc giây.', t)
    t, b = re.subn(r'(?m)^- .*[/\\]((?:frames|cuts)_\d+\.jpg)$', r'- \1', t); t, c = re.subn(r'Ghi đúng một file JSON theo đường dẫn được giao:', 'Câu trả lời chỉ gồm đúng một khối JSON theo mẫu này:', t)
    t = t.replace('bạn đã phóng to và chắc chắn', 'bạn đã so nhiều mốc giây và chắc chắn'); assert (a, b, c) == (1, len(P), 1), (a, b, c, len(P))
    if hear:
        t, n = re.subn(r'Bạn không nghe được tiếng, nên bỏ qua phần âm thanh của các tiêu chí\.', 'Bạn nghe được tiếng của video. Thêm trường `"audio"` vào JSON: `{"heard": true hoặc false, "music": "...", "speech": "lời nói, chép nguyên văn", "effects": "...", "problems": "lỗi tiếng kèm giây, hoặc không"}`. Không nghe thấy gì thì ghi `heard` là false, không đoán từ hình.', t); assert n == 1
    return [{'type': 'video_url', 'video_url': {'url': data(V, 'video/mp4')}}] + [x for p in P for x in ({'type': 'text', 'text': os.path.basename(p)}, {'type': 'image_url', 'image_url': {'url': data(p, 'image/jpeg')}})] + [{'type': 'text', 'text': t}]

def send(body):
    r = urllib.request.Request(URL, json.dumps(body).encode(), {'Authorization': 'Bearer ' + os.environ['OPENROUTER_API_KEY'], 'Content-Type': 'application/json'})
    try: return json.loads(urllib.request.urlopen(r, timeout=280).read())
    except urllib.error.HTTPError as e: return {'error': {'code': e.code, 'message': e.read().decode('utf-8', 'replace')[:500]}}

def ask(tier, content, tag, call=send):
    model, pi, po, st = TIER[tier]; worst = (40000 * pi + MAX_OUT * po) / 1e6; last = None
    for k in range(3):
        with LOCK:
            if spent() + PENDING[0] + worst > MAX_USD: raise RuntimeError(f'Dừng: đã tốn ${spent():.4f}, lượt tới có thể vượt ${MAX_USD}')
            PENDING[0] += worst
        t0 = time.time(); u = {}
        try:
            r = call({'model': model, 'max_tokens': MAX_OUT, 'reasoning': {'effort': 'medium'}, 'usage': {'include': True}, 'provider': {'max_price': {'prompt': pi, 'completion': po}}, **({'service_tier': st} if st else {}), 'messages': [{'role': 'user', 'content': content}]})
            u = r.get('usage') or {}; sec = round(time.time() - t0, 1)
        finally:
            with LOCK:
                PENDING[0] -= worst; L = json.load(open(LEDGER, encoding='utf-8')) if os.path.exists(LEDGER) else []
                L.append(dict(tag=tag, model=model, usd=u.get('cost') if u.get('cost') is not None else ((u.get('prompt_tokens') or 0) * pi + (u.get('completion_tokens') or 0) * po) / 1e6)); json.dump(L, open(LEDGER, 'w', encoding='utf-8'), indent=0)
        if 'error' in r: last = r['error']; time.sleep(4 * 2 ** k); continue
        m = r['choices'][0]; s = m['message'].get('content') or ''
        try: j = json.loads(s[s.index('{'):s.rindex('}') + 1])
        except ValueError: last = f"JSON hỏng ({m.get('finish_reason')})"; continue
        j['_run'] = dict(model=model, provider=r.get('provider'), seconds=sec, tries=k + 1, usd=L[-1]['usd'], usage={a: u.get(a) for a in ('prompt_tokens', 'completion_tokens', 'prompt_tokens_details', 'completion_tokens_details')}); return j
    raise RuntimeError(f'{tag}: {last}')

def judge(tier, name, n=1, call=send):
    d = f'{HERE}/runs/{name}'; out = f'{d}/or_{tier}_{n}.json'
    if os.path.exists(out): return json.load(open(out, encoding='utf-8'))
    if tier == 'xem-lai':
        F = [f for f in json.load(open(f'{d}/or_tieu-chuan_1.json', encoding='utf-8'))['findings'] if f.get('code') in CODES]
        if not F: return None
        c = build(d, False)[:-1] + [{'type': 'text', 'text': 'Một bộ chấm khác báo các lỗi dưới đây trong video. Với từng lỗi, tự xem lại đúng chỗ và đúng giây rồi cho biết có thấy lỗi đó thật không. Chỉ xác nhận khi chỉ ra được bằng chứng trong frame.\n' + json.dumps([dict(i=i, start=f.get('start'), end=f.get('end'), evidence=f.get('evidence')) for i, f in enumerate(F)], ensure_ascii=False) + '\nCâu trả lời chỉ gồm một khối JSON: {"results": [{"i": 0, "confirmed": true, "evidence": "thấy gì, ở giây nào"}]}'}]
        j = ask(tier, c, name, call); assert {x['i'] for x in j['results']} == set(range(len(F))), 'thiếu kết quả'
    else: j = ask(tier, build(d, tier == 'tieu-chuan' and json.load(open(d + '/case.json', encoding='utf-8'))['measures']['has_audio']), name, call); assert isinstance(j['findings'], list)
    json.dump(j, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1); return j
CODES = {'BC1', 'BC2', 'BC6'}  # lỗi logo, sản phẩm, lệch giữa các shot: đúng nhóm đã tính với Opus

if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if not os.environ.get('OPENROUTER_API_KEY'): sys.exit('Chưa đặt OPENROUTER_API_KEY')
    j = judge(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1); print(json.dumps(j and j['_run'], ensure_ascii=False), '\nTổng đã tốn $%.4f' % spent())
