"""Bộ chấm: Gemini Helium qua OpenRouter, dùng lại cách gọi và tiêu chí của Challenge 3. Sổ chi tiêu riêng: chi_tieu.json

Mỗi file được đọc hai lần. Lần 1 xem cả file. Lần 2 xem ảnh đầy đủ kèm ảnh phóng to và không biết kết quả lần 1:
  chữ: chép nguyên văn mà không được cho biết chữ đúng, code tự so
  mục khác: chọn giữa hai câu, không biết câu nào là yêu cầu, câu nào là lỗi
Chỉ ghi pass, fail hoặc na khi hai lần khớp nhau. Còn lại ghi unsure, không tự sửa.

check() trả về đúng ba phần như cũ. check_full() trả về thêm "doubt": nghi vấn ngoài checklist cần người xem.
Gọi model hỏng hoặc file hỏng thì báo JudgeError, không bao giờ thành pass."""
import base64, json, os, re, sys, threading, time, unicodedata, cv2, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'evaluator'))
import evaluate, openrouter_judge as O
O.LEDGER = HERE + '/chi_tieu.json'; O.MAX_USD = float(os.environ.get('MAX_USD', '0.5'))
O.TIER.update({'qwen4-max': ('qwen/qwen4-max', 1.43, 4.28, None), 'helium': O.TIER['xem-lai'], 'omni-flash': O.TIER['tieu-chuan']})
MODEL = os.environ.get('JUDGE_MODEL', 'helium')  # helium | omni-flash | qwen4-max
def how():  # cách đưa video cho model
    k = os.environ.get('GUI_VIDEO', 'video'); assert k in ('video', 'frame', 'video+frame'), f'GUI_VIDEO không hợp lệ: {k}'; return k
assert MODEL in O.TIER, f'JUDGE_MODEL không hợp lệ: {MODEL}'
AT_ONCE = int(os.environ.get('CHAM_CUNG_LUC', 4))  # số file chấm cùng lúc; nâng lên thì phải nâng MAX_USD theo
GATE = threading.Semaphore(AT_ONCE); CLOCK = threading.local()  # mỗi lượt gọi giữ chỗ trước một khoản lớn hơn giá thật; gọi quá nhiều cùng lúc sẽ bị báo hết tiền oan
MIME = dict(png='image/png', jpg='image/jpeg', jpeg='image/jpeg', webp='image/webp', mp4='video/mp4', mov='video/quicktime', webm='video/webm'); OK = {'pass', 'fail', 'unsure', 'na'}
# BC2 (khác với nguồn) chỉ hỏi khi có file nguồn để so
SCAN = dict(image='Q1 Q2 Q4-2 Q5-4 BC6-2 CP1 CP2-1', video='BC6 Q1 Q2 Q4-2 Q5 Q5-4 Q7 Q8 BC5 BC6-2 CP1 CP2-1')
# Tiêu chí gốc của các mã này cần dữ liệu bộ chấm không có (brief, quyền sử dụng, số đo), nên viết lại theo thứ nhìn thấy được
RULE = {'BC2': ('Khác rõ với FILE NGUỒN ở đúng phần mà file đó làm nguồn', 'Khác do góc máy, ánh sáng, hoặc khác để đúng với expected của các mục trên'),
        'Q4-2': ('Chữ chính của quảng cáo chìm vào nền tới mức khó đọc', 'Chữ trang trí hoặc chữ có sẵn trong cảnh'),
        'Q5-4': ('Vật bị biến dạng, dính vào nhau, xuyên qua nhau hoặc lơ lửng vô lý', 'Cách điệu có chủ ý, vật bị che hoặc nhòe do chuyển động'),
        'BC5': ('Giá, ngày, số liệu, công dụng mà quảng cáo nêu ra nhưng không có trong các mục trên', 'Câu cảm xúc, không nêu thông tin kiểm chứng được; số có sẵn trong bối cảnh như biển số, số nhà'),
        'BC6-2': ('Chữ hoặc số méo, vô nghĩa, ký tự hỏng, nằm ngoài các mục đã hỏi', 'Chữ nền ngoài vùng nét, chữ quá nhỏ để đọc, chữ nước ngoài viết đúng'),
        'CP2-1': ('Nhận ra được logo, nhãn hiệu có thật của một bên khác', 'Nhãn hiệu của chính sản phẩm hoặc có trong các mục trên; hoa văn không nhận ra là của ai')}
HUMAN = {'CP1'}  # người phải duyệt, không tự sửa
T = lambda s: {'type': 'text', 'text': s}
class JudgeError(RuntimeError): pass

# ---------- so chữ ----------
SAME = str.maketrans({'“': '"', '”': '"', '„': '"', '‘': "'", '’': "'", '–': '-', '—': '-', '−': '-', '\u200b': None, '\ufeff': None})
TONE = '\u0300\u0301\u0303\u0309\u0323'
def plain(s): return re.sub(r'\s+', ' ', unicodedata.normalize('NFC', str(s)).translate(SAME)).strip().strip('"\'').strip()
def norm(s): return plain(s).casefold()

TWIST = 'không|chưa|chẳng|lên đến|lên tới|tối đa|chỉ từ|trừ|no|not|never|up to|except'  # từ đứng ngay trước làm đổi nghĩa của chữ phải in
def twisted(want, got, quote=''):
    """Chữ phải in có mặt, nhưng ngay trước nó (cách tối đa một từ, cùng một vế câu) có từ đổi nghĩa mà brief không ghi."""
    bare = lambda s: norm(re.sub(r'["“”]', '', str(s))); w = r'\s?'.join(map(re.escape, bare(want).split(' ')))
    return any(bare(m[0]) not in bare(quote) for m in re.finditer(r'(?<!\w)(?:' + TWIST + r')\s+(?:[^\W\d_]+\s+)?' + w + r'(?!\w)', bare(got)))

def level(want, got, case=False, quote=''):
    """pass: khớp. soft: chỉ khác cách trình bày, để người quyết. part: đọc được một phần. fail: khác thật.
    Viết hoa toàn bộ được coi là kiểu chữ, trừ khi mục có case=true hoặc chữ gốc trộn hoa thường trong một từ."""
    a, b = [re.sub(r'(?<=\d) (?=\D)|(?<=[^\w\s]) (?=\d)', '', plain(x)) for x in (want, got)]
    if a == b: return 'pass'
    if a.casefold() == b.casefold():
        mixed = any(w not in (w.lower(), w.upper(), w[:1] + w[1:].lower()) for w in re.findall(r'[^\W\d_]+', a))
        return 'fail' if case else 'pass' if b == b.upper() and not mixed else 'soft'
    def key(s):  # bỏ dấu cách, dấu câu, chỗ đặt dấu thanh (hoà, hòa); giữ dấu thập phân và ký hiệu như % $ +
        w = [unicodedata.normalize('NFD', x) for x in s.casefold().split(' ')]
        s = ' '.join(''.join(c for c in d if c not in TONE) + ''.join(sorted(c for c in d if c in TONE)) for d in w)
        return re.sub(r'(?<!\d)[.,]|[.,](?!\d)|[\s"\'()\[\]:;!?…™®©*_-]', '', re.sub(r'(?<=\d),(?=\d)', '.', s))
    if key(a) == key(b): return 'soft'
    if re.search(r'(?<![\w.,])' + r'\s?'.join(map(re.escape, plain(want).split(' '))) + r'(?!\w|[.,]\d)', plain(got), re.I): return 'fail' if twisted(want, got, quote) else 'soft'  # có thêm chữ xung quanh
    return 'part' if b and b.casefold() in a.casefold() else 'fail'

def vote(read, want, n=1, case=False, quote=''):
    """Gộp các lần đọc (n mốc giây với video). None: không có chữ đó. '?': có nhưng không đọc được, hoặc trả lời hỏng."""
    def clean(x):
        if x is None or isinstance(x, str) and x.strip().casefold() in ('', 'null', 'none'): return None
        return str(x) if isinstance(x, (str, int, float)) and not isinstance(x, bool) else '?'
    L = [clean(x) for x in (read if isinstance(read, list) else [read])] or ['?']; S = [x for x in L if x and x.strip() != '?']
    if not S: return '?' if '?' in L or n > 1 and len(L) != n else None
    if n == 1 and '?' not in L and level(want, ' '.join(S), case) == 'pass': return 'pass'  # một câu xuống nhiều dòng
    V = [level(want, x, case, quote) for x in S]
    if 'fail' in V or n == 1 and 'part' in V: return 'fail'
    return 'pass' if set(V) == {'pass'} and L.count('?') < len(S) and (n == 1 or len(L) == n) else 'soft'

# ---------- ảnh, video ----------
def part(p):
    m = MIME[p.rsplit('.', 1)[1].lower()]; k = 'video_url' if m[0] == 'v' else 'image_url'; return {'type': k, k: {'url': O.data(p, m)}}
def body(p, kind):
    """File cần kiểm ở lượt 1. GUI_VIDEO=frame: gửi video dưới dạng các frame mỗi nửa giây, dùng khi provider không nhận video (OpenRouter đòi số dư từ $1). Khi đó không xem được chuyển động liên tục. GUI_VIDEO=video+frame: gửi cả hai."""
    if kind == 'image' or how() == 'video': return [part(p)]
    c = cv2.VideoCapture(p); n = int(np.ceil(2 * c.get(7) / (c.get(5) or 25))); F = frames(p, max(8, min(16, n)), (), 16)
    return ([part(p)] if how() == 'video+frame' else []) + [T('File là video, gửi dưới dạng các frame theo thứ tự thời gian. Giây ghi trước mỗi frame; t lấy theo giây này.')] + [y for t, x in F for y in (T(f'Giây {t}:'), jpg(shrink(x)))]
def jpg(im): return {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + base64.b64encode(cv2.imencode('.jpg', im, [1, 93])[1]).decode()}}
def kind_of(p):
    if not os.path.isfile(p) or not os.path.getsize(p): raise JudgeError(f'Không có file hoặc file rỗng: {p}')
    m = MIME.get(p.rsplit('.', 1)[-1].lower())
    if not m: raise JudgeError(f'Chưa hỗ trợ định dạng này: {p}')
    return m.split('/')[0]
def load(p):
    im = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)  # cv2.imread không mở được đường dẫn có dấu trên Windows
    if im is None: raise JudgeError(f'Không mở được ảnh: {p}')
    return im
def shrink(im, m=1600): k = min(1, m / max(im.shape[:2])); return im if k == 1 else cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)

def box(b):
    """Vùng 0-1 hợp lệ hoặc None. Model đôi khi trả về thang 0-1000."""
    try: v = [float(x) for x in b]
    except (TypeError, ValueError): return None
    if len(v) != 4 or not all(np.isfinite(v)): return None
    if max(v) > 100: v = [x / 1000 for x in v]
    if max(v) > 1.05 or min(v) < -.05: return None
    x0, y0, x1, y1 = [min(1., max(0., x)) for x in v]; return [x0, y0, x1, y1] if x1 - x0 >= .005 and y1 - y0 >= .005 else None
def crop(im, b, pad=.35, least=.04):
    h, w = im.shape[:2]; x0, y0, x1, y1 = b; px, py = max(least, (x1 - x0) * pad), max(least, (y1 - y0) * pad)
    c = im[int(max(0, y0 - py) * h):int(np.ceil(min(1, y1 + py) * h)), int(max(0, x0 - px) * w):int(np.ceil(min(1, x1 + px) * w))]
    k = min(6, max(1, 900 / max(c.shape[:2]))); return cv2.resize(c, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)
def overlap(a, b):
    i = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1])); s = lambda q: (q[2] - q[0]) * (q[3] - q[1]); return i / (s(a) + s(b) - i)
def sheet(cells, cols):
    """Ghép nhiều ảnh [(nhãn, ảnh)] vào một ảnh, để tính tiền như một ảnh."""
    w, out = 1800 // cols, []
    for r in range(0, len(cells), cols):
        g = []
        for name, im in cells[r:r + cols]:
            k = min((w - 8) / im.shape[1], w / im.shape[0]); im = cv2.resize(im, (max(1, int(im.shape[1] * k)), max(1, int(im.shape[0] * k))), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
            im = cv2.copyMakeBorder(im, 28, 0, 0, w - im.shape[1], cv2.BORDER_CONSTANT); cv2.putText(im, name, (4, 21), 0, .7, (255, 255, 255), 2); g.append(im)
        h = max(x.shape[0] for x in g); g = [cv2.copyMakeBorder(x, 0, h - x.shape[0], 0, 0, cv2.BORDER_CONSTANT) for x in g] + [np.zeros((h, w, 3), np.uint8)] * (cols - len(g)); out.append(np.hstack(g))
    return np.vstack(out)

def opening(p):
    ok, x = cv2.VideoCapture(p).read()
    if not ok: raise JudgeError(f'Không mở được video: {p}')
    return x
LONG = 1.5  # giây; shot dài hơn mức này được xem ở hai chỗ, vì chi tiết có thể trôi khỏi khung giữa chừng
def frames(p, n=8, at=(), most=None):
    """Ít nhất n frame, nhiều nhất most: giây đang bị nghi, rồi mọi shot (ngắn trước), rồi đầu cuối, rồi rải đều."""
    c = cv2.VideoCapture(p); f = c.get(5) or 25; step = max(1, round(c.get(7) / 240)); S, i = [], 0
    while c.grab():
        if i % step == 0:
            ok, x = c.retrieve()
            if ok: S.append((i, cv2.resize(x, (64, 36), interpolation=cv2.INTER_AREA).astype(np.int16)))
        i += 1
    if not S: raise JudgeError(f'Không mở được video: {p}')
    cut = [0] + [k for k in range(1, len(S)) if np.abs(S[k][1] - S[k - 1][1]).mean() > 25] + [len(S)]; shots = sorted(zip(cut, cut[1:]), key=lambda s: s[1] - s[0]); pick = []; two = lambda a, b: (b - a) * step / f >= LONG
    if most: n = max(n, min(most, sum(1 + two(*s) for s in shots) + 2))
    add = lambda k: pick.append(k) if k not in pick and len(pick) < n else None
    for t in at[:3]: add(min(range(len(S)), key=lambda k: abs(S[k][0] / f - t)))
    if len(shots) > 1:
        for a, b in shots if most else shots[:n // 2]:
            if not any(a <= k < b for k in pick): add(a + (b - 1 - a) // 4 if most and two(a, b) else (a + b - 1) // 2)
        for a, b in shots[::-1] if most else (): add(a + (b - 1 - a) * 3 // 4) if two(a, b) else None
    add(0); add(len(S) - 1)
    while len(pick) < min(n, len(S)): add(max((k for k in range(len(S)) if k not in pick), key=lambda k: min(abs(k - q) for q in pick)))
    o = []
    for k in sorted(pick):
        c.set(1, S[k][0]); ok, x = c.read()
        if ok: o.append((round(S[k][0] / f, 2), x))
    if not o: raise JudgeError(f'Không đọc được frame nào: {p}')
    return o
def whole(fr, texts, claims):
    """Các giây được gửi cả frame. Có ảnh phóng to vùng chữ thì chỉ cần một nửa số giây, cộng các giây đang bị nghi."""
    near = {min(fr, key=lambda y: abs(y[0] - t))[0] for x in claims for t in x.get('at', ())}
    return {t for i, (t, _) in enumerate(fr) if not texts or not all(x['box'] for x in texts) or i % 2 == 0 or i == len(fr) - 1 or t in near}
film = lambda p: sheet([(f'{t}s', x) for t, x in frames(p, 6)], 3)  # cả video tóm vào một ảnh
still = lambda p: shrink(load(p)) if kind_of(p) == 'image' else film(p)

def sources(parents):
    """File nguồn để so. Quá 4 file thì các file sau ghép chung một ảnh."""
    use = lambda x: words(x.get('use')) or 'không ghi'; k = 3 if len(parents) > 4 else len(parents); c = []
    for x in parents[:k]: c += [T(f'FILE NGUỒN, không phải file cần kiểm. Dùng làm nguồn cho: {use(x)}'), jpg(still(x['file']))]
    if parents[k:]: c += [T('Các FILE NGUỒN còn lại: ' + '; '.join(f'S{n}: {use(x)}' for n, x in enumerate(parents[k:], k + 1))), jpg(sheet([(f'S{n}', still(x['file'])) for n, x in enumerate(parents[k:], k + 1)], 2))]
    return c

# ---------- hai lần đọc ----------
def ask(c, tag, call):
    """None khi model trả lời nhưng không ra JSON (kể cả từ chối). Lỗi mạng, hết tiền thì báo lỗi rõ để chạy lại được."""
    try:
        t = time.time()
        with GATE:
            u = time.time()
            try:
                while True:
                    try: return O.ask(MODEL, c, tag, call)
                    except RuntimeError as e:  # chạm trần chỉ vì các lượt đang chạy giữ chỗ tiền: đợi chúng xong rồi tính lại
                        if 'Dừng: đã tốn' not in str(e) or O.PENDING[0] < 1e-6 or time.time() - u > 200: raise
                    time.sleep(.5)
            finally: getattr(CLOCK, 'log', []).append(dict(turn=tag.rsplit('#', 1)[-1], queue=round(u - t, 1), sec=round(time.time() - u, 1)))
    except Exception as e:
        if 'JSON hỏng' in str(e): return None
        raise JudgeError(f'Chưa chấm được {tag}: {type(e).__name__}: {e}') from e

def first(file, items, kind, codes, compare, fix, src, tag, call):
    q = [dict(id=x['id'], question=x['question'], expected=x['expected'], **({'case': True} if x.get('case') else {}), **({'needs': 'reference'} if ref(x) else {})) for x in items]; R = evaluate.rules(); c = list(src)
    rule = lambda k: RULE.get(k) or (R[k]['report'], R[k]['skip'])
    if compare: c += [T('BẢN CŨ, chỉ dùng để trả lời trường "side":'), jpg(still(compare))]
    c += [T('FILE CẦN KIỂM:'), *body(file, kind), T(f'''Kiểm FILE CẦN KIỂM theo từng mục. Không ai cho bạn biết file tốt hay xấu.
{json.dumps(q, ensure_ascii=False, indent=1)}

Với mỗi mục, ghi vào seen điều nhìn thấy trước (đếm, chép nguyên văn chữ, tả màu), rồi mới so với expected.
status: "pass" khi khớp; "fail" khi thấy rõ là khác; "unsure" khi có thấy nhưng quá nhỏ, mờ hoặc bị khuất; "na" khi chi tiết đó không xuất hiện trong file.
Với chữ: so từng ký tự, cả dấu và số. Xuống dòng, hoặc viết hoa toàn bộ thì vẫn khớp, trừ mục có case là true.
Với video, chỉ "pass" khi đúng suốt video; nếu "fail" thì ghi giây bắt đầu sai vào t.
box là vùng chứa chi tiết, tọa độ 0-1: [trái, trên, phải, dưới].''' + ('''

FILE NGUỒN chỉ dùng cho các mục có needs là "reference"''' + (' và mã BC2' if 'BC2' in codes else '') + '''. Nguồn cũng có thể sai, nên các mục khác chỉ so với expected: nguồn mắc cùng lỗi thì vẫn là "fail". Trong mục cần nguồn, nếu nguồn trái với expected thì theo expected. Không nguồn nào chứa phần cần so thì ghi "na".''' if src else '') + ('''

Sau đó tìm lỗi KHÁC, không trùng các mục trên, theo tiêu chí:
''' + '\n'.join(f"- {k}: báo khi {rule(k)[0]}; không báo khi {rule(k)[1]}" for k in codes) + '''
Chỉ ghi vào "other" lỗi chỉ ra được bằng hình cụ thể. Không có thì để rỗng. wrong là câu tả lỗi đang thấy, right là câu tả nếu không có lỗi, right_en là right viết bằng tiếng Anh.''' if codes else '') + (f'''

So với BẢN CŨ: phần được yêu cầu sửa là {json.dumps(list(fix), ensure_ascii=False)}. "side" ghi thay đổi ngoài phần đó mà người đặt hàng sẽ nhận ra: sản phẩm, chữ, nhân vật, bố cục, đạo cụ (loại, số lượng, màu) hoặc nơi chốn của hậu cảnh. So từng thứ một. Khác biệt nhỏ về ánh sáng, độ nét{', nhịp và đường chuyển động' if kind == 'video' else ''} thì bỏ qua. Không có thì null.''' if compare else '') + '''

Chỉ trả về một khối JSON: {"results": [{"id": "...", "seen": "...", "status": "pass|fail|unsure|na", "evidence": "...", "t": null, "box": [trái, trên, phải, dưới]}], "other": [{"code": "mã", "wrong": "...", "right": "...", "right_en": "...", "t": null, "box": [trái, trên, phải, dưới]}], "side": null}''')]
    return ask(c, tag + '#1', call)

def second(im, fr, texts, claims, compare, src, tag, call):
    """texts: [{m, question, box}]; claims: [{m, a, b, box}]. m là mã trung tính, vì tên mục có thể để lộ đáp án."""
    c = list(src); vid = im is None
    if compare: c += [T('BẢN CŨ, chỉ để so thay đổi:'), jpg(still(compare))]
    if not vid:
        c += [T('FILE CẦN KIỂM, ảnh đầy đủ:'), jpg(shrink(im))]; G = []
        for x in texts + claims:
            if not x['box']: continue
            g = next((g for g in G if overlap(g[0], x['box']) > .7), None); g[1].append(x['m']) if g else G.append((x['box'], [x['m']]))
        k = 6 if len(G) > 7 else len(G)
        for b, m in G[:k]: c += [T(f"Phóng to cho {', '.join(m)}:"), jpg(crop(im, b))]
        if G[k:]: c += [T('Phóng to cho các mục còn lại, có ghi mã:'), jpg(sheet([(' '.join(m), crop(im, b)) for b, m in G[k:]], 3))]
    else:
        zoom, full = [x for x in texts if x['box']], whole(fr, texts, claims)
        c += [y for t, x in fr if t in full for y in (T(f'FILE CẦN KIỂM, giây {t}:'), jpg(shrink(x)))]; per = max(2, -(-len(zoom) // 3))
        for i in range(0, len(zoom), per): c += [T('Phóng to vùng chữ theo từng giây, có ghi mã và giây:'), jpg(sheet([(f"{x['m']} {t}s", crop(y, x['box'], 1, .08)) for x in zoom[i:i + per] for t, y in fr], 4))]
    c.append(T('Trả lời từng mục, chỉ dựa vào các hình trên. Vùng phóng to có thể bị trật; khi đó tìm chi tiết trong hình đầy đủ.\n' + (f"FILE NGUỒN chỉ dùng cho {', '.join(x['m'] for x in claims if x.get('ref'))}; các mục khác chỉ nhìn FILE CẦN KIỂM.\n" if src else '') + ('\nCHÉP CHỮ. Chép đúng từng ký tự nhìn thấy trong FILE CẦN KIỂM, cả hoa thường và dấu, không đoán, không sửa chính tả. Không có chữ đó, hoặc bị che, bị cắt một phần: null. Có chữ nhưng mờ hoặc méo không đọc được: "?".' + (f" Mỗi mục là một danh sách đúng {len(fr)} phần tử, theo thứ tự các giây {', '.join(str(t) for t, _ in fr)}; giây không có hình thì null." if vid else '') + '\n' + '\n'.join(f"- {x['m']}: {x['question']}" for x in texts) if texts else '') + ('\nCHỌN CÂU ĐÚNG. "a" hoặc "b" khi chỉ một câu đúng; "both" khi cả hai đều đúng; null khi không kết luận được.\n' + '\n'.join(f"- {x['m']}: a) {x['a']}  b) {x['b']}" for x in claims) if claims else '') + '\nChỉ trả về một khối JSON: {"read": {"mã": ' + ('["chữ ở giây đầu", null, "?"]' if vid else '"chữ"') + '}, "choose": {"mã": "a|b|both|null"}}'))
    return ask(c, tag + '#2', call)

# ---------- đọc câu trả lời ----------
def seconds(t):
    try: p = [float(x) for x in str(t).strip().rstrip('s').split(':')]; return round(sum(x * 60 ** k for k, x in enumerate(p[::-1])), 2) if np.isfinite(p).all() else None
    except ValueError: return None
words = lambda s: s.strip() if isinstance(s, str) else '' if s is None else json.dumps(s, ensure_ascii=False)
rows = lambda x: [y for y in x if isinstance(y, dict)] if isinstance(x, list) else []
ref = lambda x: x.get('needs') == 'reference' and x.get('kind') != 'text'  # chữ thì so với brief, không so với nguồn

def answers(j, I):
    L = (j or {}).get('results'); A = {}
    for x in rows([dict(v, id=k) for k, v in L.items() if isinstance(v, dict)] if isinstance(L, dict) else L):
        i, s = str(x.get('id')).strip(), str(x.get('status')).strip().lower()
        if i not in I: continue
        x = dict(x, id=i, status=s if s in OK else 'unsure', seen=words(x.get('seen')), evidence=words(x.get('evidence')), box=box(x.get('box')), t=seconds(x.get('t')))
        if i in A and A[i]['status'] != x['status']: x.update(status='unsure', evidence='bộ chấm trả lời mục này hai lần, trái nhau')
        A[i] = x
    return A

def side_of(x):
    x = 'có thay đổi, bộ chấm không tả' if x is True else words(x or None); return None if norm(x).rstrip('.') in ('', 'null', 'none', 'không', 'không có', 'no', '[]', '{}') else x

def check_full(*a, **k):
    """_check kèm timing: mỗi lượt gọi model chờ chỗ bao lâu (queue), gọi bao lâu (sec, gồm cả các lần thử lại)."""
    CLOCK.log = []; r = _check(*a, **k); return dict(r, timing=CLOCK.log)

def _check(file, items, kind=None, scan=True, compare=None, fix=(), tag='', call=O.send, parents=(), must=None, aspect=None):
    """parents: [{file, use}], chỉ gửi kèm khi có mục needs="reference". Không có nguồn thì các mục đó là na.
    must: mã các mục mà file này bắt buộc phải có (brief.preflight_full tính từ prompt); vắng mặt là fail, không phải na. None: theo trường must của từng mục.
    aspect: '9:16', code tự đo, không tốn tiền.
    Trả về results {mục: ...}, found (lỗi ngoài checklist hai lần đều thấy), side, doubt (nghi vấn cho người xem)."""
    kind = kind_of(file); im = load(file) if kind == 'image' else None; size = (im if im is not None else opening(file)).shape; compare = compare or None; doubt = []
    if compare and kind_of(compare) != kind: raise JudgeError(f'Bản cũ khác loại file: {compare}')
    if aspect and re.fullmatch(r'\d+(\.\d+)?:\d+(\.\d+)?', str(aspect)):
        a, b = map(float, aspect.split(':'))
        if a and b and abs(size[1] / size[0] * b / a - 1) > .03: doubt.append(dict(code='CP3-1', evidence=f'File {size[1]}×{size[0]}, yêu cầu {aspect}', why='sai tỉ lệ khung hình (code đo)', t=None, box=None))
    parents = [dict(p) for p in parents or ()]; order = [x['id'] for x in items]; alone = {x['id']: dict(id=x['id'], seen='', status='na', evidence='Không có file nguồn để so', t=None, box=None) for x in items if ref(x) and not parents}
    I = {x['id']: x for x in items if x['id'] not in alone}; src = sources(parents) if any(map(ref, I.values())) else []
    codes = (['BC2'] if src else []) + SCAN[kind].split() if scan else []; full = lambda R: {i: R.get(i) or alone[i] for i in order}
    if not I and not codes and not compare: return dict(results=full({}), found=[], side=None, doubt=doubt)
    for k in range(2):  # trả lời hỏng hoàn toàn thì hỏi lại đúng một lần
        j = first(file, list(I.values()), kind, codes, compare, fix, src, tag, call); A = answers(j, I)
        if A or not I and j: break
    if not j: doubt.append(dict(code=None, evidence='Bộ chấm không trả lời được cho file này', why='cần người xem cả file', t=None, box=None))
    j = j or {}; R = {i: A.get(i) or dict(id=i, seen='', status='unsure', evidence='bộ chấm không trả lời', t=None, box=None) for i in I}

    other, seen = [], set()
    for o in rows(j.get('other')) if scan else []:
        o = dict(code=str(o.get('code')).strip(), wrong=words(o.get('wrong')), right=words(o.get('right')), en=words(o.get('right_en')) or None, t=seconds(o.get('t')), box=box(o.get('box')))
        if not o['wrong'] or (o['code'], norm(o['wrong'])) in seen: continue
        seen.add((o['code'], norm(o['wrong'])))
        if o['code'] not in codes or norm(o['right']) in ('', norm(o['wrong'])): doubt.append(dict(code=o['code'], evidence=o['wrong'], why='báo không đủ mã hoặc câu đối chiếu', t=o['t'], box=o['box']))
        else: other.append(o)
    side = side_of(j.get('side')) if compare else None

    # chuẩn bị lần 2: mục chữ thì chép, mục khác thì chọn giữa hai câu
    texts, cl = [], []; nay = lambda s: f'Không đúng như câu sau: {s}'; fits = lambda x: x.get('applies', 'all') in ('all', kind)
    need = lambda i: scan and fits(I[i]) and (i in must if must is not None else bool(I[i].get('must')))
    for i, x in I.items():
        r = R[i]; s = r['status']; at = [r['t']] if r['t'] is not None else []
        if s == 'na' and (not fits(x) or x.get('kind') == 'action' and kind == 'image'): continue
        if x.get('kind') == 'text': texts.append(dict(id=i, question=re.sub(re.escape(str(x['expected'])), '…', x['question'], flags=re.I) if x['expected'] else x['question'], box=r['box'] if s != 'na' else None)); continue
        if s == 'unsure': continue
        told = r['seen'] or r['evidence']; good, bad = x['expected'], told if s == 'fail' and norm(told) not in ('', norm(x['expected'])) else nay(x['expected'])
        if s == 'na' and ref(x): good, bad = [f"FILE CẦN KIỂM {y} chủ thể mà câu này hỏi tới: {x['question']}" for y in ('có', 'không có')] if need(i) else [f"{y} để so cho câu hỏi: {x['question']}" for y in ('Cả FILE NGUỒN và FILE CẦN KIỂM đều có phần cần nhìn', 'FILE NGUỒN hoặc FILE CẦN KIỂM không có phần cần nhìn')]
        elif s == 'na' and not need(i): good, bad = [f"{y} để trả lời câu hỏi: {x['question']}" for y in ('Có thấy chi tiết', 'Không thấy chi tiết nào')]
        cl.append(dict(id=i, good=good, bad=bad, at=at, ref=ref(x), box=r['box'] if s == 'fail' or s == 'pass' and ref(x) else None))  # mục đạt thì xem ở ảnh đầy đủ, không tốn thêm ảnh
    cl += [dict(id=('other', n), good=o['right'], bad=o['wrong'], box=o['box'], at=[o['t']] if o['t'] is not None else [], ref=o['code'] == 'BC2') for n, o in enumerate(other)]
    if compare: keep = 'Ngoài phần được yêu cầu sửa, sản phẩm, chữ, nhân vật, bố cục, đạo cụ và nơi chốn của hậu cảnh vẫn như BẢN CŨ'; cl.append(dict(id=('side',), good=keep + '.' + (f" Phần được yêu cầu sửa: {'; '.join(map(str, fix))}" if fix else ''), bad=side or nay(keep), box=None))
    if not texts and not cl: return dict(results=full(R), found=[], side=side, doubt=doubt)
    for n, x in enumerate(texts + cl): x['m'] = f'm{n + 1}'
    for n, x in enumerate(cl): x['key'] = 'ab'[n % 2]; x['a'], x['b'] = (x['bad'], x['good']) if x['key'] == 'a' else (x['good'], x['bad'])  # đảo chỗ để không đoán được
    fr = None if im is not None else frames(file, 8, [t for x in cl for t in x.get('at', ())] + [R[x['id']]['t'] for x in texts if R[x['id']]['t'] is not None], 16)
    k = second(im, fr, texts, cl, compare, src if any(x.get('ref') for x in cl) else [], tag, call) or {}
    read, ch = [k.get(x) if isinstance(k.get(x), dict) else {} for x in ('read', 'choose')]
    pick = {x['id']: {x['key']: 'bad', 'ab'[x['key'] == 'a']: 'good'}.get(str(ch.get(x['m'])).strip().lower().rstrip(').')) for x in cl}

    def settle(i, status, why=None, **kw):
        r = R[i]; r.update(first=r['status'], **kw); r['status'] = status
        if status == 'unsure': r['evidence'] = f"{why}. Lần 1 ghi: {r['evidence'] or r['seen'] or 'không rõ'}"; r['why'] = why
        elif status == 'fail' and r['first'] == 'na': r['evidence'] = f"Không thấy trong file dù file này phải có: {I[i]['expected']}"
    for x in texts:
        i, w = x['id'], I[x['id']]; s, got = R[i]['status'], read.get(x['m'], '?')
        # vật di chuyển ra khỏi vùng phóng to thì chữ bị cụt do cách cắt, không phải lỗi của video
        if fr and isinstance(got, list) and len(got) == len(fr): got = [None if t not in whole(fr, texts, cl) and isinstance(g, str) and level(w['expected'], g) == 'part' else g for (t, _), g in zip(fr, got)]
        v = vote(got, w['expected'], len(fr) if fr else 1, w.get('case'), w.get('quote') or ''); kw = dict(read=got)
        if v is None and s in ('na', 'fail'): settle(i, 'fail' if need(i) else 'na' if s == 'na' else 'unsure', 'Lần 2 không thấy chữ này', **kw)
        elif v in ('pass', 'fail') and v == s:
            if s == 'fail' and fr and R[i]['t'] is None and isinstance(got, list): R[i]['t'] = next((t for (t, _), g in zip(fr, got) if vote(g, w['expected'], 1, w.get('case'), w.get('quote') or '') == 'fail'), None)
            settle(i, s, **kw)
        else: settle(i, 'unsure', {'soft': 'Chữ chỉ khác cách trình bày (hoa thường, dấu cách, dấu câu), có thêm chữ, hoặc không đọc được đủ', '?': 'Lần 2 không đọc được chữ', None: 'Lần 2 không thấy chữ này'}.get(v, 'Hai lần đọc chữ khác nhau' if s != 'unsure' else 'Lần 1 nhìn không rõ'), **kw)
    for i in I:
        if i not in pick: continue
        s, p = R[i]['status'], pick[i]
        if p == ('good' if s == 'pass' else 'bad'): settle(i, 'fail' if s == 'na' and need(i) else s)
        else: settle(i, 'unsure', 'Hai lần xem trái nhau' if p else 'Lần 2 không kết luận được')
    found = []
    for n, o in enumerate(other):
        p = pick['other', n]
        if p == 'bad' and o['code'] not in HUMAN: found.append(dict(question=f"File có đúng như sau không: {o['right']}", expected=o['right'], en=o['en'], evidence=o['wrong'], code=o['code'], box=o['box'], t=o['t']))
        else: doubt.append(dict(code=o['code'], evidence=o['wrong'], why='phải do người duyệt' if p == 'bad' else 'hai lần xem trái nhau' if p else 'lần 2 không kết luận được', t=o['t'], box=o['box']))
    p = pick.get(('side',))
    # chỉ bỏ cảnh báo khi lần 2 nói rõ là không hỏng; không kết luận được thì vẫn giữ, để không nhận nhầm bản xấu
    if side and p == 'good': doubt.append(dict(code='side', evidence=side, why='hai lần xem trái nhau về thay đổi ngoài ý muốn', t=None, box=None)); side = None
    elif compare and not side and p != 'good': doubt.append(dict(code='side', evidence='Có thể có thay đổi ngoài phần được yêu cầu sửa', why='hai lần xem trái nhau' if p else 'lần 2 không kết luận được', t=None, box=None))
    return dict(results=full(R), found=found, side=side, doubt=doubt)

def check(file, items, kind, scan=True, compare=None, fix=(), tag='', call=O.send, **kw):
    """Trả về (kết quả từng mục, lỗi ngoài checklist đã xác nhận, thay đổi ngoài ý muốn)."""
    x = check_full(file, items, kind, scan, compare, fix, tag, call, **kw); return x['results'], x['found'], x['side']

def unchecked(kind, reference=False):
    """Tiêu chí của Challenge 3 mà bộ chấm này không xét, để báo cáo ghi rõ. BR1-BR4 và BC1 chỉ được xét khi có trong checklist."""
    done = {c.split('-')[0] for c in SCAN[kind].split()} | {'BR1', 'BR2', 'BR3', 'BR4', 'BC1'} | ({'BC2'} if reference else set()); moving = set('BR5 BR6 BC6 BC7 BC8 Q5 Q6 Q7 Q8 Q9 Q10 CP5'.split())
    return {c: r['name'] for c, r in evaluate.rules().items() if c not in done and not (kind == 'image' and c in moving)}
