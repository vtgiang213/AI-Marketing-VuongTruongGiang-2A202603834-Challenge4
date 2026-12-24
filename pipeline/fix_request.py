"""Viết yêu cầu sửa video gửi cho agent, bằng ngôn ngữ tự nhiên. Không gọi model.
Chỉ nêu lỗi và kết quả mong muốn, không dạy cách làm: thử trên decal 1555, cách này mất 8 phút, có hướng dẫn từng bước mất 23 phút (mỗi cách một lần).
Phần cần giữ nguyên luôn được ghi, vì bản sửa nhanh từng đổi màu cả video."""
import re
sec = lambda x: f'{x:.2f}'.rstrip('0').rstrip('.').replace('.', ',')
def line(s): s = re.sub(r'\s+', ' ', re.sub(r'\s*Lần 1 ghi:.*', '', str(s or ''))).strip(); return s if s.endswith(('.', '?', '!')) or not s else s + '.'
def what(c):
    """Vật mang chữ, lấy từ câu hỏi của mục: 'Tem vàng ở đuôi xe ghi số gì?' -> 'Tem vàng ở đuôi xe'."""
    return c.get('what') or re.sub(r'\s*(ghi|viết|đọc|in|hiện|là)?\s*(số|chữ|dòng chữ|là)?\s*(gì|nào)\s*\?*\s*$', '', c.get('question') or '', flags=re.I).strip(' ?')
def wrong(c, r): e = line(r.get('evidence') or r.get('seen')); return f'{what(c)}: {e[:1].lower() + e[1:]}' if c.get('kind') == 'text' and what(c) else e
def want(c): return f'{what(c) or "Chữ ở đó"} đọc rõ đúng từng ký tự: "{c["expected"]}"{", " + c["like"] if c.get("like") else ""}.' if c.get('kind') == 'text' else line(c['expected'])
def when(r):
    a = r.get('span') or ([r['t'], r['t']] if r.get('t') is not None else None)
    return 'Cả video' if not a else f'{sec(a[0])}–{sec(a[1])} giây' if a[1] > a[0] else f'Giây {sec(a[0])}'

def write(fix, refs=(), measures=None, failed=()):
    """fix: [(mục, kết quả chấm)]. refs: [cách dùng của từng ảnh kèm]. failed: những điều chưa đạt ở lần sửa trước."""
    m = measures or {}; L = sorted(fix, key=lambda x: (x[1].get('span') or [x[1].get('t') or 0])[0]); one = len(L) == 1
    out = ['Sửa video1.' + ''.join(f' Ảnh image{k} là {str(u).rstrip(".")}.' for k, u in enumerate(refs, 1)), '', 'LỖI']
    out += [('' if one else f'{k}. ') + f'{when(r)}: {wrong(c, r)}' for k, (c, r) in enumerate(L, 1)]
    out += ['', 'KẾT QUẢ MONG MUỐN'] + [('- ' if one else f'{k}. ') + want(c) for k, (c, _) in enumerate(L, 1)]
    out += ['- Chỗ được sửa vẫn giữ kích thước, viền và vị trí như cũ, trông tự nhiên trong suốt đoạn, kể cả khi ra tới mép khung hình.',
            '- Mọi thứ khác giữ nguyên: màu và độ sáng của cả video, chữ khác, chuyển động' + (', âm thanh' if m.get('has_audio', True) else '') + (f", thời lượng {sec(m['duration_s'])} giây" if m.get('duration_s') else ', thời lượng') + (f", khung hình {m['width']}×{m['height']}" if m.get('width') else '') + '.']
    if failed: out += ['', 'LẦN SỬA TRƯỚC CHƯA ĐẠT'] + [f'- {line(x)}' for x in dict.fromkeys(failed) if x]
    return '\n'.join(out + ['', 'Nếu phải tạo lại shot bằng AI thì hỏi tôi trước.'])
