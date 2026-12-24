"""Lỗi nào tự sửa, lỗi nào hỏi user, lỗi nào chỉ ghi nhật ký. Mức nặng nhẹ lấy thẳng từ RUBRIC của Challenge 3 (block, must, warn). Không gọi model.

Tự sửa khi đủ ba điều kiện: có căn cứ để đối chiếu, hai lượt chấm cùng thấy, không thể là cố ý."""
import evaluate_rules as E
ALWAYS = {'BC7', 'CP1', 'CP2'}                   # đọc sai tên brand, an toàn nội dung, bản quyền: luôn do người quyết
TASTE = {'BR2', 'BC8', 'Q3', 'Q4', 'Q6', 'Q7'}   # có thể là cố ý: phong cách, giọng, bố cục, thời gian hiện chữ, nhịp
OBVIOUS = {'Q1', 'Q5', 'BC2', 'BC6'}             # không có trong brief vẫn tự sửa được: cơ thể biến dạng, vật biến dạng, khác file gốc, logo hoặc chữ méo
KIND = dict(text='BR3', count='BR1', color='BR1', look='BR1', action='BR4')
base = lambda c: (c.get('code') or KIND.get(c.get('kind'), 'BR1')).split('-')[0]
taste = lambda c: base(c) in TASTE and not str(c.get('code') or '').startswith('Q4-2')  # chữ chìm vào nền tới mức khó đọc thì không ai cố ý
level = lambda c: E.RULES[base(c)]['level']
from_brief = lambda c: bool(c.get('expected')) and not c['id'].startswith('moi_')

def route(c, r):
    """fix | ask | log | None (không có gì phải làm). c: mục checklist, r: kết quả chấm của mục đó."""
    if r['status'] not in ('fail', 'unsure'): return None
    if r.get('by') == 'người': return 'fix'  # user đã xác nhận là lỗi
    if c.get('rider'): return 'log'  # chỉ đi kèm lần sửa khác, không tự gọi một lần sửa
    b = base(c)
    if r['status'] == 'unsure': return 'log' if c.get('minor') and level(c) == 'warn' and b not in OBVIOUS else 'ask'
    if b in ALWAYS or taste(c) or c.get('ambiguous'): return 'ask'
    return 'fix' if from_brief(c) or b in OBVIOUS or c.get('measured') else 'ask'  # measured: code đo được là trái yêu cầu

def weigh(d):
    """Nghi vấn của bộ chấm (chỉ một lượt thấy, hoặc loại phải do người quyết). hold: chưa được giao | ask: vẫn giao, kèm câu hỏi | log: chỉ ghi nhật ký | None: đã trả lời."""
    if d.get('answer'): return None
    if d.get('minor'): return 'log'
    k = str(d.get('code') or ''); b = k.split('-')[0]
    if not d.get('code') or b in ALWAYS or k.startswith('Q4-2') or b in E.RULES and E.RULES[b]['level'] != 'warn': return 'hold'  # không chấm được file, an toàn, bản quyền, tỉ lệ khung, chữ, logo, sản phẩm
    return 'ask' if b in OBVIOUS or k == 'side' else 'log'
def doubts(s, i, *want):
    n = s['nodes'][i]; return [(k, d) for k, d in enumerate(n['versions'][n['cur']].get('doubt') or []) if weigh(d) in want] if n['cur'] is not None else []

def below(c, r):
    """Lỗi này có làm file chưa đủ mức sàn để giao không. Chưa chắc về chữ, logo, sản phẩm cũng là chưa đủ. Chuyện ý muốn và chi tiết phụ thì vẫn giao."""
    k = route(c, r)
    if k == 'fix': return not c.get('minor')
    return k == 'ask' and not taste(c) and not (c.get('ambiguous') and r['status'] == 'fail')

def user_view(s, C):
    """Thứ user nhận một lần, khi hệ thống đã làm hết việc: file đạt, file chưa đạt kèm lý do, câu hỏi về ý muốn."""
    good, bad, ask, log = [], [], [], []
    for i in C.order(s):
        n = s['nodes'][i]
        if n['kind'] == 'asset': continue
        if i in s.get('late', ()): bad.append(dict(file=i, wrong=[], unchecked=True)); continue  # đang chờ một lượt kiểm chưa về
        if n['cur'] is None: bad.append(dict(file=i, wrong=[], unchecked=True) if n['versions'] else dict(file=i, wrong=['chưa tạo được'])); continue  # có file mà chưa kiểm xong thì không được giao như đã kiểm
        L = [(C.item(s, c), r) for c, r in n['versions'][n['cur']]['results'].items()]; low = [(c, r) for c, r in L if below(c, r)]
        hold = [d['evidence'] for _, d in doubts(s, i, 'hold')]; log += [dict(file=i, code=d.get('code'), seen=d['evidence'], why=d['why']) for _, d in doubts(s, i, 'log') if not any(c.get('rider') and c['question'] == d.get('question') for c, _ in L)] + [dict(file=i, code=c.get('code'), seen=r['evidence'], why='lỗi nhỏ, chỉ sửa kèm lần sửa khác') for c, r in L if c.get('rider') and route(c, r)]
        if low or hold: bad.append(dict(file=i, wrong=[c['expected'] for c, r in low if r['status'] == 'fail'], unclear=[c['expected'] for c, r in low if r['status'] == 'unsure'], check=hold)); continue
        good.append(i); ask += [dict(file=i, question=c['question'], seen=r.get('evidence'), options=['Giữ nguyên', f"Sửa thành: {c['expected']}"]) for c, r in L if route(c, r) == 'ask']
        ask += [dict(file=i, question='Chỗ này có phải lỗi không?', seen=d['evidence'], options=['Không phải lỗi, giữ nguyên', 'Đúng là lỗi, sửa lại']) for _, d in doubts(s, i, 'ask')]
    return dict(ready=good, not_ready=bad, questions=ask, noted=log)  # noted: cho team vận hành, không hiện cho user
