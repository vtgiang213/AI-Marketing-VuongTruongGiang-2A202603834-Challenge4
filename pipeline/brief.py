"""Đọc brief thành checklist, và soát prompt trước khi tốn credits. AI đề xuất, code kiểm lại câu trích.
Phần nào của brief không vào checklist đều phải hiện ra cho người thấy, không được lặng lẽ biến mất."""
import json, re, ambiguity as nghia
from judge import O, T, norm, plain, rows, words
KIND = {'text', 'count', 'color', 'look', 'action'}
QUOTED = r'"([^"\n]+)"'
fits = lambda c, n: n['id'] in c['only'] if c.get('only') else c.get('applies', 'all') in ('all', n['kind'])

def pieces(q):
    """Câu trích, và từng đoạn của nó khi AI lược bớt bằng dấu ba chấm."""
    return [p for p in map(norm, re.split(r'\.{3}|…', q)) if p]
def inside(q, B): return norm(q) in B if norm(q) else False
def quoted(q, B): return inside(q, B) or len(pieces(q)) > 1 and all(p in B for p in pieces(q))

def coverage(text, keep, noted=()):
    """Code soát, không gọi AI. Trả về phần brief mà checklist và danh sách ghi chú chưa nhắc tới."""
    out = []; Q = {q for x in list(keep) + list(noted) for q in [norm(x.get('quote') or '')] + pieces(x.get('quote') or '') if q}
    for line in filter(None, map(plain, text.split('\n'))):
        n = norm(line); show = line if len(line) == len(n) else n; mark = [False] * len(n)
        for q in Q:
            if n in q: mark = [True] * len(n)
            for m in re.finditer(re.escape(q), n): mark[m.start():m.end()] = [True] * len(q)
        a = 0
        for m in [*re.finditer(r'[.;,!?:](?=\s|$)', n), None]:
            b = m.start() if m else len(n); w = [i for i in range(a, b) if n[i].isalnum()]
            # nhãn đứng trước dấu hai chấm ("Sản phẩm:") không phải là yêu cầu
            if w and not (m and m[0] == ':') and sum(mark[i] for i in w) * 2 < len(w): out.append(dict(type='uncovered', quote=show[a:b].strip(' "'), dropped='chưa có mục nào trong checklist kiểm ý này'))
            a = b + 1
    E = '\n'.join(norm(x['expected']) for x in keep) + '\n' + '\n'.join(norm(x.get('quote') or '') for x in noted); B = plain(text); seen = set()
    for s in re.findall(QUOTED, B) + re.findall(r'(?<![\w.,])\d+(?:[.,:/]\d+)*%?', B):
        k = norm(s).rstrip('.,;')
        if k and k not in seen and not re.search((r'(?<![\d.,])' if k[0].isdigit() else r'(?<!\w)') + re.escape(k) + (r'(?!\d|[.,]\d)' if k[-1].isdigit() else r'(?!\w)'), E) and not any(k in norm(o['quote']) for o in out): out.append(dict(type='exact', quote=s, dropped='chữ hoặc số này có trong brief nhưng không mục nào trong checklist đòi đúng nó'))
        seen.add(k)
    return out

def compile(text, tag='brief', call=O.send):
    """Trả về (checklist, những thứ người cần xem). Phần sau có trường type:
    rejected (mục AI đề xuất bị loại) | uncovered, exact (brief có mà checklist thiếu) | conflict (brief tự mâu thuẫn) | vague (không kiểm được) | info (thông tin nền)."""
    if not plain(text): raise ValueError('Brief rỗng')
    j = O.ask('xem-lai', [T(f'''Tách brief thành checklist để kiểm từng file ảnh, video của chiến dịch.
BRIEF:
{text}

Mỗi mục là MỘT chi tiết nhìn thấy được và trả lời dứt khoát được là đúng hay sai. Câu có nhiều chi tiết (chất liệu và màu, vật và vị trí) thì tách thành nhiều mục. Không lặp cùng một yêu cầu.
Mỗi mục phải trả lời được độc lập: mục về vị trí, màu, hình dáng thì gọi chi tiết khác bằng vai trò (tên sản phẩm, dòng giá, ô chứa số...), không ghi lại giá trị cụ thể của mục khác. Nếu giá trị đó sai thì chỉ một mục được sai.
quote: chép NGUYÊN VĂN đoạn trong brief làm căn cứ. kind: text (chữ, số phải đúng từng ký tự) | count | color | look | action.
expected: với text thì chỉ ghi đúng chuỗi ký tự, giữ nguyên hoa thường và dấu như brief; loại khác thì ghi một câu mô tả. en: yêu cầu đó bằng tiếng Anh, giữ nguyên chữ cần in.
question: câu hỏi trung lập, nói rõ vị trí, không để lộ đáp án. applies: "all" nếu mọi file phải đúng, "image" hoặc "video" nếu brief chỉ yêu cầu riêng loại đó.
needs: "reference" khi yêu cầu là giống, nhất quán với một file khác (cùng chủ thể, bối cảnh, phong cách...) và phải nhìn file nguồn mới trả lời được; còn lại null. Chi tiết brief đã tả bằng lời thì tách thành mục riêng, needs null.
must: true khi brief buộc chi tiết này PHẢI có mặt trong mọi file thuộc applies; false khi chỉ cần đúng nếu nó xuất hiện, khi là điều cấm, hoặc khi brief không nói rõ.
case: true chỉ với text mà brief nói rõ phải đúng cách viết hoa thường.

Mọi phần còn lại của brief phải nằm trong notes, không bỏ im lặng: type "vague" là yêu cầu cảm tính, không kiểm dứt khoát được bằng mắt; "info" là thông tin nền, không phải yêu cầu.
senses: khi yêu cầu có từ hiểu được theo nhiều nghĩa, cho ra các hình khác nhau rõ rệt, và chính brief không nói rõ nghĩa nào, thì ghi word là từ đó và senses là từng nghĩa: label (tên nghĩa, ngắn, cùng một từ thì dùng cùng bộ label ở mọi mục), expected và en viết lại đầy đủ theo nghĩa đó. expected và en của mục giữ nguyên độ mơ hồ, không tự chọn. Từ chỉ khác nhau chút ít về sắc độ thì không tính. Còn lại senses là [].
conflicts: các cặp yêu cầu trong brief không thể cùng đúng trong một file. Yêu cầu riêng cho ảnh và riêng cho video thì không tính.
Chỉ trả về JSON: {{"items": [{{"id": "ten_ngan", "kind": "...", "question": "...", "expected": "...", "en": "...", "quote": "...", "applies": "all|image|video", "needs": null, "must": false, "case": false, "word": null, "senses": [{{"label": "...", "expected": "...", "en": "..."}}]}}], "notes": [{{"type": "vague|info", "quote": "...", "why": "..."}}], "conflicts": [{{"quote": "...", "quote2": "...", "why": "..."}}]}}''')], tag, call)
    if not isinstance(j.get('items'), list): raise ValueError('Bộ đọc brief không trả về danh sách items')
    keep, drop, B, P = [], [], norm(text), plain(text)
    def twin(x, k): return norm(x['expected']) == norm(k['expected']) and (x['applies'] == k['applies'] or k['applies'] == 'all') and (norm(x['quote']) in norm(k['quote']) or norm(k['quote']) in norm(x['quote']))
    for n, x in enumerate(rows(j['items'])):
        x = dict(x, expected=words(x.get('expected')), question=words(x.get('question')), quote=words(x.get('quote')), must=x.get('must') is True, case=x.get('case') is True, applies=x.get('applies') if x.get('applies') in ('all', 'image', 'video') else 'all'); m = None
        if x.get('kind') not in KIND: x['kind'] = 'look'  # lạ loại thì vẫn giữ yêu cầu
        if x.get('needs') != 'reference' or x['kind'] == 'text': x.pop('needs', None)
        x['senses'] = nghia.senses(x); x['word'] = words(x.get('word')) or x['quote']; x.update(ambiguous=True) if x['senses'] else [x.pop(k, None) for k in ('senses', 'word', 'ambiguous')]
        if x['kind'] == 'text' and plain(x['expected']):
            r = r'(?<!\w)' + re.escape(plain(x['expected'])) + r'(?!\w)'; m = re.search(r, P) or re.search(r, P, re.I)
            if m: x['expected'] = m[0]  # lấy hoa thường theo brief, không theo AI
        why = 'thiếu câu hỏi hoặc yêu cầu' if not x['expected'] or not x['question'] else 'câu trích không có trong brief' if not quoted(x['quote'], B) else 'chữ cần in không có trong brief' if x['kind'] == 'text' and not m else 'trùng nội dung' if any(twin(x, k) for k in keep) else None
        i = re.sub(r'\s+', '_', words(x.get('id'))) or f'muc_{n + 1}'; i = 'm_' + i if i.startswith('moi_') else i; used = {k['id'] for k in keep}  # moi_ dành cho lỗi mới phát hiện
        x['id'] = i if i not in used else next(f'{i}_{k}' for k in range(2, 999) if f'{i}_{k}' not in used)
        (drop if why else keep).append(dict(x, type='rejected', dropped=why) if why else x)
    # một chữ in sai chỉ được làm sai một mục: bỏ chuỗi chữ đó khỏi các mục hỏi về vị trí, màu, hình dáng
    V = sorted({k['expected'] for k in keep if k['kind'] == 'text'}, key=len, reverse=True)
    for k in keep:
        if k['kind'] != 'text':
            for f in ('expected', 'question', 'en'):
                for v in V: k[f] = re.sub(r'\s*["“]' + re.escape(v) + r'["”]', '', words(k.get(f)))
            for y in k.get('senses') or []:
                for f in ('expected', 'en'):
                    for v in V: y[f] = re.sub(r'\s*["“]' + re.escape(v) + r'["”]', '', y[f])
    if not keep: raise ValueError('Không tách được mục nào kiểm được từ brief: ' + '; '.join(sorted({d['dropped'] for d in drop})))
    notes = [dict(type=x['type'], quote=words(x.get('quote')), dropped=words(x.get('why')) or 'không kiểm được') for x in rows(j.get('notes')) if x.get('type') in ('vague', 'info', 'ambiguous') and quoted(words(x.get('quote')), B)]
    clash = [dict(type='conflict', quote=words(x.get('quote')), quote2=words(x.get('quote2')), dropped='brief tự mâu thuẫn: ' + words(x.get('why'))) for x in rows(j.get('conflicts')) if quoted(words(x.get('quote')), B) and quoted(words(x.get('quote2')), B)]
    clash += [dict(type='conflict', quote=a['quote'], quote2=b['quote'], dropped=f"cùng một câu hỏi mà hai đáp án: {a['expected']} / {b['expected']}") for n, a in enumerate(keep) for b in keep[n + 1:] if norm(a['question']) == norm(b['question']) and norm(a['expected']) != norm(b['expected']) and (a['applies'] == b['applies'] or 'all' in (a['applies'], b['applies']))]
    return keep, drop + clash + coverage(text, keep, notes) + notes

def preflight_full(checklist, nodes, tag='soat_prompt', call=O.send):
    """conflicts: prompt trái checklist, phải sửa. warnings: chỗ đáng xem lại, không chặn.
    must: {file: [mục phải có mặt trong file đó, suy từ prompt]}, đưa cho judge.check(must=...)."""
    P = {n['id']: n for n in nodes if n['kind'] != 'asset' and n.get('prompt')}; C = {c['id']: c for c in checklist}
    if not P: return dict(conflicts=[], warnings=[], must={})
    j = O.ask('xem-lai', [T(f'''Tìm chỗ prompt TRÁI với yêu cầu. Prompt không nhắc tới một yêu cầu thì không tính là trái.
YÊU CẦU: {json.dumps([dict(id=c['id'], question=c['question'], expected=c['expected'], applies=c.get('only') or c.get('applies', 'all')) for c in checklist], ensure_ascii=False)}
PROMPT: {json.dumps([dict(id=i, kind=n['kind'], prompt=n['prompt'], sources=n.get('use') or n.get('parents') or []) for i, n in P.items()], ensure_ascii=False)}
quote: chép NGUYÊN VĂN đoạn trong prompt gây trái.
present: với từng prompt, id các yêu cầu mà CHỦ THỂ được hỏi chắc chắn phải nhìn thấy trong file, theo đúng prompt đó, kể cả khi chủ thể lấy từ file nguồn. Chỉ xét chủ thể có mặt hay không, không xét đúng sai. Không ghi yêu cầu mà prompt không đưa chủ thể vào khung, yêu cầu là điều cấm, hoặc chi tiết có thể nằm ngoài khung.
Chỉ trả về JSON: {{"conflicts": [{{"node": "...", "item": "...", "quote": "...", "why": "..."}}], "present": {{"id prompt": ["id yêu cầu"]}}}}''')], tag, call)
    if not isinstance(j.get('conflicts'), list): raise ValueError('Bộ soát prompt không trả về danh sách conflicts')
    G = j.get('present') if isinstance(j.get('present'), dict) else {}; must = {i: [c for c in dict.fromkeys(map(str, G[i])) if c in C and fits(C[c], P[i])] for i in P if isinstance(G.get(i), list)}
    X, W = [], []
    for x in rows(j['conflicts']):
        i, c = words(x.get('node')), words(x.get('item'))
        if i not in P or c not in C or not fits(C[c], P[i]): continue
        if inside(words(x.get('quote')), norm(P[i]['prompt'])): X.append(x)
        else: W.append(dict(x, type='unproven', why='AI báo trái nhưng câu trích không có trong prompt: ' + words(x.get('why'))))
    texts = [c for c in checklist if c.get('kind') == 'text']
    for i, n in P.items():
        p = plain(n['prompt']); said = norm(p); has = lambda c: re.search(r'(?<!\w)' + re.escape(norm(c['expected'])) + r'(?!\w)', said)
        W += [dict(node=i, item=c['id'], type='missing', why=f"brief buộc phải có nhưng prompt không đưa vào khung: {c['expected']}") for c in checklist if c.get('must') and fits(c, n) and i in must and c['id'] not in must[i]]
        # file có cha thì chữ có thể đi theo ảnh cha, nên chỉ nhắc với file không có cha
        if not n.get('parents'): W += [dict(node=i, item=c['id'], type='missing', why=f"prompt không ghi nguyên văn chữ phải in: {c['expected']}") for c in texts if fits(c, n) and not has(c) and (c['id'] in must[i] if i in must else True)]
        W += [dict(node=i, item=None, type='extra', why=f'prompt để trong ngoặc kép một chuỗi không có trong checklist: {q}') for q in dict.fromkeys(re.findall(QUOTED, p)) if not any(norm(q).rstrip('.,') in norm(c['expected']) or norm(c['expected']) in norm(q) for c in texts)]
    return dict(conflicts=X, warnings=W, must=must)

def preflight(checklist, nodes, tag='soat_prompt', call=O.send):
    """Tìm chỗ prompt trái với checklist, trước khi tạo file."""
    return preflight_full(checklist, nodes, tag, call)['conflicts']
