"""Nhớ lỗi AI từng thấy ở từng file (nhận ra file theo nội dung), để lần kiểm sau không tự làm lỗi biến mất. Không gọi model.
Lỗi nhớ được trở thành một mục phải trả lời ở lần kiểm sau: hai lượt cùng thấy đạt, hoặc user nói không phải lỗi, thì mới bỏ."""
import hashlib, json, os
import campaign as C, final_video as F
KEEP = ('question', 'expected', 'en', 'code', 'whole', 'ambiguous')
FILE = 'loi_da_thay.json'; _H = {}
def key(p):
    t = os.stat(p); k = (os.path.abspath(p), t.st_mtime_ns, t.st_size)
    if k not in _H:
        with open(p, 'rb') as f: _H[k] = hashlib.file_digest(f, 'sha256').hexdigest()
    return _H[k]
def load(D): p = f'{D}/{FILE}'; return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
def save(D, M): p = f'{D}/{FILE}'; json.dump(M, open(p + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, indent=1); os.replace(p + '.tmp', p)

def learn(D, s):
    """Ghi lại sau mỗi lần kiểm. Lỗi code đo được thì không cần nhớ, vì lần nào đo cũng ra."""
    M = load(D); old = json.dumps(M)
    for i, n in s['nodes'].items():
        for x in n['versions'] if n['kind'] != 'asset' else ():
            p = f"{D}/{x['ref']['file']}"
            if not x['checked'] or not os.path.exists(p): continue
            L = M.setdefault(key(p), {})
            for c, r in x['results'].items():
                y = C.item(s, c)
                if not c.startswith('moi_') or y.get('measured') or r.get('recalled') or r.get('carried'): continue
                # câu hỏi gộp về các shot lệch nhau: nhớ từng ý, để lần sau hỏi được bộ chấm
                Z = [dict(question=q, expected=e, code=k, whole=True, ambiguous=True) for k, _, q, e in F.SAME if e in y['expected']] if y.get('whole') and y.get('ambiguous') else []
                for z in Z or [{k: y[k] for k in KEEP if y.get(k)}]:
                    if r['status'] == 'fail': L[z['question']] = dict(z, **{k: r[k] for k in ('evidence', 't', 'span') if r.get(k) is not None})
                    elif r['status'] == 'pass': L.pop(z['question'], None)
    M = {k: v for k, v in M.items() if v}
    if json.dumps(M) != old: save(D, M)

def recall(D, s):
    """Đưa lỗi từng thấy ở đúng file đang dùng vào checklist. File đã kiểm xong mà chưa trả lời mục này thì mục đó là chưa chắc, không phải đạt."""
    M = load(D); out = []
    for i, n in s['nodes'].items():
        if n['kind'] == 'asset' or not n['versions']: continue
        x = n['versions'][n['cur'] if n['cur'] is not None else -1]; p = f"{D}/{x['ref']['file']}"
        if not os.path.exists(p): continue
        mine = C.items(s, i)
        for q, z in M.get(key(p), {}).items():
            if any(y['question'] == q or z.get('whole') and y.get('whole') and (z['expected'] in y['expected'] or y['id'] in x['results'] and x['results'][y['id']].get('by') == 'người') for y in mine): continue
            c = C.new_id(s); s['checklist'].append(dict(id=c, only=[i], kind='look', **{k: z[k] for k in KEEP if k in z})); out.append(c)
            if x['checked']: x['results'][c] = dict(status='unsure', evidence=f"Lần kiểm trước thấy: {z['evidence']} Lần này chưa xem lại.", recalled=True, **{k: z[k] for k in ('t', 'span') if k in z})
    return out
