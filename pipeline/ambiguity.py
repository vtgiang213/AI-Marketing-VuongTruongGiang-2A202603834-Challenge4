"""Từ hiểu được nhiều nghĩa trong brief (ví dụ "xanh đậm"): nhìn ảnh user đưa trước, ảnh không nói được hoặc không có ảnh thì hỏi user, mỗi từ một câu."""
import json
import judge as J
norm = J.norm
def senses(x):
    """Các nghĩa AI nêu cho một mục, đã lọc: đủ nhãn, đủ yêu cầu, ít nhất hai nghĩa khác nhau. Chữ phải in đúng từng ký tự thì không có chuyện hai nghĩa."""
    if x.get('kind') == 'text': return []
    L = {norm(J.words(y.get('label'))): dict(label=J.words(y.get('label')), expected=J.words(y.get('expected')), en=J.words(y.get('en'))) for y in J.rows(x.get('senses')) if all(J.words(y.get(k)) for k in ('label', 'expected', 'en'))}
    return list(L.values()) if len(L) > 1 else []
def pending(checklist): return [c for c in checklist if c.get('ambiguous') and c.get('senses')]
def pick(c, label, by, file=None):
    y = next((y for y in c['senses'] if norm(y['label']) == norm(label)), None)
    if y: c.update(expected=y['expected'], en=y['en'], ambiguous=False, settled=dict(word=c['word'], label=y['label'], by=by, file=file))
    return bool(y)

def look(L, files, call, tag):
    """Hai lượt, lượt sau đảo thứ tự lựa chọn và không biết lượt trước. Chỉ nhận khi hai lượt chọn cùng một nghĩa. Trả về {mã mục: nhãn}."""
    got = []
    for turn in (0, 1):
        M = {f'q{n}': (c, c['senses'][::-1] if turn else c['senses']) for n, c in enumerate(L, 1)}
        Q = [dict(id=q, question=c['question'], options={chr(65 + k): y['expected'] for k, y in enumerate(S)}) for q, (c, S) in M.items()]
        j = J.ask([*[p for f in files for p in (J.T(f"Ảnh, dùng làm: {f.get('use') or 'nguồn'}"), J.jpg(J.still(f['file'])))], J.T(f'''Nhìn ảnh và chọn câu mô tả đúng với thứ thật sự nhìn thấy.
{json.dumps(Q, ensure_ascii=False)}
Trả lời "none" nếu ảnh không có chi tiết đó, nhìn không rõ, không câu nào đúng, hoặc các ảnh cho đáp án khác nhau. Không đoán.
Chỉ trả về JSON: {{"answers": [{{"id": "q1", "seen": "mô tả ngắn thứ nhìn thấy", "pick": "A"}}]}}''')], f'{tag}#nghia{turn + 1}', call) or {}
        A = {}
        for x in J.rows(j.get('answers')):
            q, k = J.words(x.get('id')), J.words(x.get('pick')).upper()
            if q in M and len(k) == 1 and 0 <= ord(k) - 65 < len(M[q][1]): A[M[q][0]['id']] = M[q][1][ord(k) - 65]['label']
        got.append(A)
        if not A: break  # lượt đầu không thấy gì thì khỏi tốn lượt hai
    return {i: a for i, a in got[0].items() if len(got) == 2 and got[1].get(i) == a}

def settle(checklist, trusted, call=J.O.send, tag='brief'):
    """trusted: ảnh user đưa, [{file, use}]. Sửa checklist tại chỗ, trả về các từ còn phải hỏi user.
    Ảnh do AI tạo không được dùng: AI vẽ sai nghĩa thì cái sai sẽ thành chuẩn chấm cho cả bộ."""
    L, files = pending(checklist), list(trusted)
    if L and files:
        A = look(L, files, call, tag); [pick(c, A[c['id']], 'ảnh của user', files[0]['file']) for c in L if c['id'] in A]
        for c in pending(checklist):  # cùng một từ trong cùng brief, các mục khác đều đã hiểu một kiểu thì hiểu theo
            S = {norm(k['settled']['label']) for k in checklist if k.get('settled') and norm(k['settled']['word']) == norm(c['word'])}
            if len(S) == 1: pick(c, S.pop(), 'ảnh của user', files[0]['file'])
    return questions(checklist)

def questions(checklist):
    """Mỗi từ một câu hỏi, dù từ đó nằm ở nhiều mục."""
    out = {}
    for c in pending(checklist):
        o = out.setdefault(norm(c['word']), dict(word=c['word'], options=[], items=[])); o['items'].append(c['id']); o['options'] += [y['label'] for y in c['senses'] if norm(y['label']) not in map(norm, o['options'])]
    return list(out.values())
def answer(checklist, word, label): return sum(pick(c, label, 'user') for c in pending(checklist) if norm(c['word']) == norm(word))
