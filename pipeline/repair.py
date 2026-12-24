"""Chọn cách sửa và viết yêu cầu gửi bộ tạo. Chỉ là luật: không gọi model, không biết chiến dịch nào, sản phẩm nào.

Nguyên tắc: ảnh đính kèm đang mang lỗi sẽ cạnh tranh với câu lệnh. Lần sửa sau phải đổi thật một trong ba thứ: ảnh đính kèm, cấu trúc prompt, danh sách chữ cần in.
  from_parents   prompt gốc + file cha đã sửa (lỗi thừa hưởng)
  edit_previous  bản cũ làm nền, chỉ nêu chỗ cần đổi, không gửi lại prompt gốc
  edit_locked    như trên, kèm danh sách những mục đang đúng phải giữ
  rebuild        bỏ bản cũ; yêu cầu đứng đầu, nhắc lại mục đang đúng, prompt gốc xuống cuối
  respec         như rebuild, và cắt khỏi prompt gốc các vế nói về đúng chi tiết đang sai
  simplify       chỉ cho video có file cha: bỏ hẳn prompt gốc, cảnh lấy từ file cha"""
import hashlib, json, re, unicodedata
OLD = ('edit_previous', 'edit_locked')  # các cách có đính kèm bản cũ
STRUCT = ('text', 'count', 'action')  # ảnh cũ nói thẳng ra giá trị sai; màu và kiểu dáng thì sửa trên bản cũ trước
# nhóm tiêu chí mà tạo lại hình không giải quyết được: claim, chính sách, thời lượng, âm thanh, thông số file
HUMAN = set('BC5 CP1 BR5 BR6 BC7 BC8 Q9 Q10 CP3'.split())
HINT = dict(text='Print the quoted text with its exact characters, including accents and letter case.', count='The required number must be right across the whole frame, including the background and the edges.',
            color='The light and nearby objects must not change the required colors.', action='The required action has priority over any other movement or pose.')
STOP = set('the and with for from that this are was has have its his her their not only one any all into onto over under there which must should keep same reads read text printed print shows show shown visible clearly image video photo frame shot'.split())
flat = lambda t: re.sub(r'\s+', ' ', unicodedata.normalize('NFC', str(t))).strip()
norm = lambda t: flat(t).strip('"“”\'').casefold()
en = lambda c: c.get('en') or c['expected']

def key(job):
    """Hai yêu cầu tương đương khi cùng ảnh đính kèm và chú thích, cùng prompt, cùng chữ cần in. Khác hoa thường, khoảng trắng hay thứ tự liệt kê thì vẫn là một.
    Chữ cần in thì so đúng từng ký tự. Thứ tự các phần trong prompt được tính là khác."""
    refs = sorted([json.dumps(r['ref'], sort_keys=True), norm(r['use'])] for r in job['refs'])
    return hashlib.sha1(json.dumps([job['kind'], job.get('aspect'), job.get('duration'), norm(job['prompt']), refs, sorted({flat(t) for t in job.get('typography') or []})], ensure_ascii=False).encode()).hexdigest()[:16]

def wrong(c, r):
    """Giá trị sai nhìn thấy, chỉ khi dùng được trong prompt tiếng Anh: chữ đọc được, con số, hoặc seen_en nếu bộ chấm có trả. Không thì None."""
    r = r or {}; k = c.get('kind'); s = flat(r.get('seen') or '')
    if k == 'text':
        L = r.get('read'); L = [flat(x) for x in (L if isinstance(L, list) else [L]) if x not in (None, '', 'null')]
        L = [x for x in dict.fromkeys(L) if norm(x) != norm(c['expected'])] or ([s] if s and norm(s) != norm(c['expected']) and len(s.split()) <= len(c['expected'].split()) + 2 else [])
        return ' / '.join(L)[:120] or None
    n = set(re.findall(r'\d+', s)) if k == 'count' else ()
    return n.pop() if len(n) == 1 else flat(r.get('seen_en') or '')[:160] or None

def outcome(fix, items, base, new, side=None):
    """Lần sửa trước cho kết quả gì: same (vẫn sai y như cũ) | other (sai kiểu khác, hoặc không đọc được) | broke (đúng chỗ cần sửa nhưng hỏng chỗ khác) | side | ok.
    Không so được hai giá trị sai thì coi là same, vì khi đó bỏ ảnh cũ là an toàn hơn."""
    left = [c for c in fix if new.get(c, {}).get('status') != 'pass']
    if left:
        w = [(wrong(items[c], base.get(c)), wrong(items[c], new.get(c))) for c in left if new.get(c, {}).get('status') == 'fail']
        return 'same' if any(not a or not b or norm(a) == norm(b) for a, b in w) else 'other'
    bad = lambda R: {c for c, r in R.items() if r['status'] in ('fail', 'unsure')}
    return 'broke' if bad(new) - bad(base) else 'side' if side else 'ok'

clauses = lambda p: [x for x in re.split(r'(?<=[.;:,!?])\s+|\n+', p) if x.strip()]
def words(t): return {w for w in re.findall(r'[^\W\d_]{3,}', t.casefold()) if w not in STOP}
def suspects(prompt, fix, items):
    """Các vế trong prompt gốc nhắc tới đúng chi tiết đang sai mà không nói đủ yêu cầu, nên có thể trái với yêu cầu. Từ nào có ở nhiều mục (tên sản phẩm...) thì không tính."""
    W = [words(en(c)) for c in items]; top = max(2, len(W) // 4); out = []
    K = [{w for w in words(en(c)) if sum(w in x for x in W) <= top} for c in fix]
    return [x for x in clauses(prompt) if any(words(x) & k and not k <= words(x) for k in K)]
def certain(prompt, fix, quotes=()):
    """Phần chắc chắn trái yêu cầu: đoạn mà bước soát prompt đã chỉ ra, hoặc vế ghi đúng chuỗi chữ sai đang thấy."""
    out = [q for q in quotes if q and norm(q) in norm(prompt)]
    for c, r in fix:
        w = wrong(c, r) if c.get('kind') == 'text' else None
        for v in (w or '').split(' / '):
            if len(v) > 1: out += [x for x in clauses(prompt) if re.search(r'(?<!\w)' + re.escape(norm(v)) + r'(?!\w)', norm(x)) and norm(c['expected']) not in norm(x)]
    return list(dict.fromkeys(out))
def cut(prompt, parts):
    for q in parts: prompt = re.sub(r'\s+'.join(map(re.escape, q.split())), ' ', prompt, flags=re.I)
    return re.sub(r'[^\S\n]+', ' ', prompt).strip(' ,;:')

def ladder(x):
    """Thứ tự các cách nên thử, tính từ tính chất chung của lỗi và kết quả lần trước. x: xem build()."""
    H = x['history']; last = H[-1][1] if H else None; video = x['kind'] == 'video'
    old_wins = any(m in OLD and o == 'same' for m, o in H)  # đã thấy ảnh cũ thắng câu lệnh thì không gửi nó nữa
    # file con đã có hình được dùng: sửa trên nó, kèm cha đúng làm chuẩn; tạo lại từ cha sẽ mất bối cảnh, bố cục
    if x['inherited']: first = (['edit_previous'] if x['old'] else []) + ['from_parents', 'rebuild', 'respec']
    elif x['clean_parents'] and any(c.get('kind') in STRUCT for c, _ in x['fix']): first = ['rebuild', 'respec', 'edit_previous']
    else: first = ['edit_previous', 'rebuild', 'respec']
    lost = last == 'broke' and H[-1][0] not in OLD  # hỏng thêm khi gửi prompt gốc mà không có bản cũ: nghi prompt trước
    L = first if last is None else ['respec'] + first if last == 'same' else ['respec', 'edit_locked', 'rebuild'] if lost else ['edit_locked', 'rebuild', 'respec'] if last in ('broke', 'side') else ['rebuild', 'respec'] + first
    if video: L = [m for m in L if m not in OLD] + ['simplify']  # đính kèm một video làm tham chiếu: chưa kiểm chứng nên không dùng
    used = {m for m, _ in H}
    return [m for m in dict.fromkeys(L) if m not in used and not (m in OLD and (old_wins or not x['old'])) and not (m == 'respec' and not x['suspects']) and not (m == 'simplify' and not x['parents'])]

def at(r):
    try: a, b, c, d = map(float, r.get('box')); return f' at about {(a + c) * 50:.0f}% from the left and {(b + d) * 50:.0f}% from the top' if 0 < (c - a) * (d - b) < .5 else ''
    except (TypeError, ValueError): return ''
def need(c, r=None, again=False, video=False):
    """Một dòng yêu cầu. again: đã sửa hỏng mục này rồi, chữ ngắn thì đánh vần ra."""
    t = en(c); e = flat(c['expected']); k = c.get('kind')
    if k == 'text' and e not in flat(t): t += f' Exact text: "{e}".'
    if r is None: return '\n- ' + t
    if k == 'text' and again and len(e) <= 24: t += ' Characters in order: ' + ' '.join('(space)' if y == ' ' else y for y in e) + '.'
    if video and k != 'action': t += ' It holds in every frame.'
    return '\n- ' + t
hints = lambda x: ''.join('\n' + HINT[k] for k in dict.fromkeys(c.get('kind') for c, _ in x['fix']) if k in HINT)
def ban(bad):
    """Nói rõ chi tiết nào trong ảnh đính kèm không được chép theo."""
    return '. Do NOT copy these details from it, they are wrong there: ' + '; '.join((f'"{w}"' if c.get('kind') == 'text' else w) + f' (must be: {en(c)})' if (w := wrong(c, r)) else f'whatever it shows for "{en(c)}"' for c, r in bad) if bad else ''

def fit(refs, parents, most):
    """Vừa giới hạn ảnh đính kèm: chỉ bỏ file cha đang mang lỗi, nhiều lỗi bỏ trước, và ghi vào dropped. over > 0: còn thừa mà toàn nguồn đúng (hoặc bản làm nền), không tự bỏ."""
    drop = []; most = len(refs) if most is None else most
    for p in sorted((p for p in parents if p['bad']), key=lambda p: -len(p['bad'])):
        if len(refs) > most: refs = [r for r in refs if r['node'] != p['node']]; drop.append(p['node'])
    return dict(refs=refs, over=max(0, len(refs) - most), **(dict(dropped=drop) if drop else {}))

def build(mode, x):
    """x: kind, prompt, fix [(mục, kết quả)], keep [mục đang đúng], parents [{node, ref, use, bad, good}], old {node, ref} | None, again {mã mục}, suspects, history, inherited, clean_parents, cut (các đoạn đã cắt khỏi prompt), gen (khả năng bộ tạo)."""
    refs = [dict(node=p['node'], ref=p['ref'], use=p['use'].rstrip('. ') + ban(p['bad']) + ('. This one shows the corrected details as they should be.' if mode in OLD and p['good'] else '')) for p in x['parents']]
    if mode in OLD: refs.insert(0, dict(x['old'], use='base image to edit: keep its composition and every correct detail' + ban(x['fix'])))
    F = fit(refs, x['parents'], x['gen']['max_refs']); refs = F['refs']
    keep = ''.join(need(c) for c in x['keep']); vid = x['kind'] == 'video'
    fix = ''.join(need(c, r, c['id'] in x['again'], vid) for c, r in x['fix']) + hints(x); typo = []
    if mode == 'from_parents': p = x['prompt'] + '\n\nRequirements. These override anything above:' + fix
    elif mode in OLD:
        p = 'Edit the attached base image. Change only this:' + ''.join(need(c, r, c['id'] in x['again']) + (f' The wrong detail is{at(r)} of the base image.' if at(r) else '') for c, r in x['fix']) + hints(x)
        p += ('\n\nThese are correct now and must stay as they are:' + keep if mode == 'edit_locked' and keep else '') + '\n\nEverything else stays exactly as in the base image.'
    else:
        p = 'Requirements. They have priority over everything else:' + fix + ('\n\nThese must also be true:' + keep if keep else '')
        scene = cut(x['prompt'], x['suspects']) if mode == 'respec' else x['prompt']
        if mode == 'simplify': p += '\n\nTake the scene, the subjects and the style from the attached references. One continuous shot. No movement beyond what the requirements describe.'
        elif scene: p += '\n\nScene description. Where it disagrees with the requirements, follow the requirements:\n' + scene
        if not refs: p += '\n\nNo reference is attached. If the description mentions one, follow the requirements instead.'
        if not vid and x['gen']['typography']: typo = list(dict.fromkeys(flat(c['expected']) for c in [c for c, _ in x['fix']] + x['keep'] if c.get('kind') == 'text'))
    return dict(mode=mode, prompt=p, typography=typo, cut=x['cut'] + (x['suspects'] if mode == 'respec' else []), **F)
