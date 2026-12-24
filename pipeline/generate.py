"""Đầu nối tạo ảnh. Mọi đầu nối cùng một kiểu: make(job, folder, out) -> dict(file=..., usd=...). Đổi công cụ tạo ảnh thì thêm một đầu nối, phần còn lại giữ nguyên.
Hiện có: nano (Nano Banana 3 qua OpenRouter). Dream chạy qua MCP nên dùng lệnh `next` và `made` của run.py."""
import base64, json, os, cv2, numpy as np
import judge
O = judge.O; MODEL = os.environ.get('IMAGE_MODEL', 'google/gemini-nano-banana-3'); WORST = .12
ABLE = dict(nano=dict(kinds=['image'], typography=False, max_refs=6), dream=dict(kinds=['image', 'video'], typography=False, max_refs=5))

def nano(job, folder, out, call=O.send):
    c = []
    for n, r in enumerate(job['refs'], 1): c += [judge.T(f"Reference image {n}: {r['use']}"), judge.part(os.path.join(folder, r['ref']['file']))]
    c.append(judge.T(job['prompt'] + (('\n\nPrint these strings exactly, character by character: ' + ', '.join(f'"{t}"' for t in job['typography'])) if job.get('typography') else '') + '\n\nReturn one image only.')); last = None
    for k in range(2):
        with O.LOCK:
            if O.spent() + O.PENDING[0] + WORST > O.MAX_USD: raise RuntimeError(f'Dừng: đã tốn ${O.spent():.4f}, tạo thêm một ảnh có thể vượt ${O.MAX_USD}')
            O.PENDING[0] += WORST
        u = {}
        try: r = call(dict(model=MODEL, modalities=['image', 'text'], max_tokens=8000, usage=dict(include=True), messages=[dict(role='user', content=c)], **({'image_config': {'aspect_ratio': job['aspect']}} if job.get('aspect') else {}))); u = r.get('usage') or {}
        finally:
            with O.LOCK:
                O.PENDING[0] -= WORST; L = json.load(open(O.LEDGER, encoding='utf-8')) if os.path.exists(O.LEDGER) else []
                L.append(dict(tag=f"tạo {os.path.basename(os.path.abspath(folder))}/{job['node']}", model=MODEL, usd=u.get('cost') if u.get('cost') is not None else 0 if 'error' in r else WORST)); json.dump(L, open(O.LEDGER, 'w', encoding='utf-8'), indent=0, ensure_ascii=False)
        m = {} if 'error' in r else r['choices'][0]['message']; I = m.get('images') or []
        if not I: last = r.get('error') or m.get('content') or 'không có ảnh'; continue
        im = cv2.imdecode(np.frombuffer(base64.b64decode(I[0]['image_url']['url'].split(',', 1)[1]), np.uint8), 1)
        assert im is not None, 'ảnh hỏng'; cv2.imwrite(os.path.join(folder, out), im); return dict(file=out, usd=L[-1]['usd'], size=list(im.shape[1::-1]))
    raise RuntimeError(f"{job['node']}: {last}")
def _dream(*a): raise RuntimeError('Dream chỉ gọi được qua MCP: dùng lệnh next rồi made')
MAKERS = dict(nano=nano, dream=_dream)
