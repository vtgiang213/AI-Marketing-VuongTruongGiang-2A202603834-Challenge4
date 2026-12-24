"""Đầu nối Dream: đổi một việc của campaign.py thành lời gọi đúng định dạng Dream, chờ render, tải file, và chỉ đưa file đạt mức sàn vào thư viện.
File này không tự gọi mạng tới Dream. Nơi dùng đưa vào call(operation, contract_hash, arguments, idempotency_key) -> dict; bên trong Dream thì đó là lời gọi nội bộ, bên ngoài thì là MCP.
Định dạng lấy từ search_operations ngày 24/12/2026 (dream_ops.json). Dream đổi định dạng thì contractHash đổi, và lời gọi bị từ chối thay vì chạy sai."""
import hashlib, json, os, re, time, urllib.request
import triage as T
_P = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dream_ops.json')
OPS = json.load(open(_P, encoding='utf-8')) if os.path.exists(_P) else {}  # định dạng lệnh của Dream là tài liệu nội bộ nên không kèm trong repo
ABLE = dict(kinds=['image', 'video'], typography=False, max_refs=5)  # Dream nhận 40 ảnh, nhưng tuỳ model chỉ dùng 3-16 ảnh; 5 là mức giả định
SECONDS = (4, 6, 8)
class Refused(RuntimeError): pass

def problems(schema, v, at=''):
    """Kiểm dữ liệu theo JSON Schema, đủ các luật mà Dream đang dùng. Trả về danh sách chỗ sai."""
    if 'const' in schema: return [] if v == schema['const'] else [f'{at}: phải là {schema["const"]}']
    if 'anyOf' in schema: return [] if any(not problems(x, v, at) for x in schema['anyOf']) else [f'{at}: không khớp lựa chọn nào']
    out, t = [], schema.get('type'); kind = dict(string=str, array=list, object=dict, boolean=bool, integer=int, number=(int, float))
    if t and (not isinstance(v, kind[t]) or t in ('integer', 'number') and isinstance(v, bool)): return [f'{at}: phải là {t}']
    if t == 'object':
        P = schema.get('properties', {}); out += [f'{at}.{k}: thiếu' for k in schema.get('required', []) if k not in v]
        if schema.get('additionalProperties') is False: out += [f'{at}.{k}: Dream không nhận trường này' for k in v if k not in P]
        for k in v: out += problems(P[k], v[k], f'{at}.{k}') if k in P else []
    n = len(v) if t in ('string', 'array') else v if t in ('integer', 'number') else 0
    lo = {'string': 'minLength', 'array': 'minItems'}.get(t, 'minimum'); hi = {'string': 'maxLength', 'array': 'maxItems'}.get(t, 'maximum')
    if n < schema.get(lo, n) or n > schema.get(hi, n): out.append(f'{at}: {n} ngoài mức cho phép')
    if t == 'array': out += [e for i, x in enumerate(v) for e in problems(schema.get('items', {}), x, f'{at}[{i}]')]
    return out

def payload(job, node=None):
    """Một việc generate -> (operation, arguments). Báo lỗi rõ nếu Dream không nhận được, trước khi tốn credits."""
    node = node or {}; refs = []
    for r in job['refs']:
        i = r['ref'].get('id') or ''
        if not re.match(r'(artifact|asset|upload):.', i): raise Refused(f"{job['node']}: ảnh kèm {r['ref'].get('file') or i} chưa có trong Dream, cần tải lên trước")
        refs.append(dict(ref=i, caption=r.get('use') or 'Reference; keep it identical'))
    a = dict(prompt=job['prompt'] + (('\n\nPrint these strings exactly, character by character: ' + ', '.join(f'"{t}"' for t in job['typography'])) if job.get('typography') else ''), refs=refs, count=1)
    if job.get('aspect'): a['aspectRatio'] = job['aspect']
    if job['kind'] == 'video':
        want = job.get('duration') or SECONDS[0]; fit = [x for x in SECONDS if x >= want]
        if not fit: raise Refused(f"{job['node']}: cần {want} giây, một lần tạo của Dream tối đa {SECONDS[-1]} giây")
        a.update(durationSeconds=fit[0], generateAudio=bool(node.get('audio')))
        first = next((r['ref']['id'] for r in job['refs'] if r['node'] == node.get('first_frame')), refs[0]['ref'] if len(refs) == 1 else None)  # không ghi firstFrame thì Dream chỉ coi ảnh là tham khảo
        if first: a['firstFrame'] = first
    op = 'generate_video' if job['kind'] == 'video' else 'generate_image'; bad = problems(OPS[op]['inputSchema'], a, op)
    if bad: raise Refused(f"{job['node']}: " + '; '.join(bad))
    return op, a

def one_key(name, job, version, again=0):
    """Khoá chống tạo trùng: cùng một việc thì luôn ra cùng khoá, nên gọi lại sau sự cố không bị trừ credits hai lần."""
    return hashlib.sha256(json.dumps([name, job['node'], version, job['prompt'], [r['ref'] for r in job['refs']], again], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:40]

def download(url, path):
    b = urllib.request.urlopen(url, timeout=60).read(); open(path + '.tmp', 'wb').write(b); os.replace(path + '.tmp', path)

class Dream:
    def __init__(self, call, fetch=download, wait=time.sleep, every=5, most=600): self.send, self.fetch, self.wait, self.every, self.most = call, fetch, wait, every, most
    def call(self, op, a, key=None): return self.send(op, OPS[op]['contractHash'], a, key)

    def make(self, job, folder, out, node=None, name='', version=1):
        """Tạo một file rồi chờ xong. Render hỏng phía Dream thì thử lại đúng một lần. Trả về dict(id, file)."""
        op, a = payload(job, node); why = None
        for again in (0, 1):
            r = self.call(op, a, one_key(name, job, version, again)); passed = 0
            while True:
                s = self.call('check_render_status', dict(requestId=r['requestId']))
                if s['settled']: break
                if passed >= self.most: raise RuntimeError(f"{job['node']}: quá {self.most} giây chưa xong, requestId {r['requestId']}. Chạy lại sẽ chờ tiếp lần render này")
                self.wait(self.every); passed += self.every
            o = s['outputs'][0]
            if o['status'] == 'done': self.fetch(o['previewUrl'], os.path.join(folder, out)); return dict(id=o['artifacts'][0], file=out, usd=0)  # link có hạn 2 giờ nên tải ngay, không lưu link
            why = o.get('reason') or o['status']
        raise RuntimeError(f"{job['node']}: Dream render hỏng hai lần ({why})")

    def deliver(self, s, C):
        """Chỉ đưa vào thư viện các file đạt mức sàn."""
        L = [s['nodes'][i]['versions'][s['nodes'][i]['cur']]['ref']['id'] for i in T.user_view(s, C)['ready']]
        for k in range(0, len(L), 24): self.call('finalize', dict(refs=L[k:k + 24]))
        return L
