"""Chấm chạy nền, cho nơi giới hạn thời gian mỗi lời gọi (connector của Dream: 30 giây, 100.000 ký tự).
start(...) trả mã ngay; get(mã) trả đang chạy hoặc kết quả. Cùng một yêu cầu thì cùng một mã, nên gọi trùng không tốn tiền chấm hai lần. Kết quả nằm trên đĩa nên tắt máy vẫn còn."""
import hashlib, json, os, threading
from concurrent.futures import ThreadPoolExecutor
LIMIT = 100_000
class Queue:
    def __init__(self, folder, work, n=3): self.d, self.work, self.pool, self.live, self.lock = folder, work, ThreadPoolExecutor(n), set(), threading.Lock(); os.makedirs(folder, exist_ok=True)
    def _p(self, i): return os.path.join(self.d, i + '.json')
    def _save(self, i, o):
        with open(self._p(i) + '.tmp', 'w', encoding='utf-8') as f: json.dump(o, f, ensure_ascii=False)
        os.replace(self._p(i) + '.tmp', self._p(i))
    def _read(self, i):
        with open(self._p(i), encoding='utf-8') as f: return json.load(f)
    def _run(self, i, a):
        try: o = dict(status='done', result=self.work(**a))
        except Exception as e: o = dict(status='error', error=str(e)[:500])
        with self.lock: self._save(i, dict(o, args=a)); self.live.discard(i)
    def _go(self, i, a): self.live.add(i); self.pool.submit(self._run, i, a)
    def start(self, **a):
        i = hashlib.sha256(json.dumps(a, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:24]
        with self.lock:
            if not os.path.exists(self._p(i)) or self._read(i)['status'] == 'error': self._save(i, dict(status='running', args=a)); self._go(i, a)
        return dict(checkId=i)
    def get(self, i):
        with self.lock:
            if not (len(i) == 24 and i.isalnum() and os.path.exists(self._p(i))): return dict(status='error', error='không có mã này')
            o = self._read(i)
            if o['status'] == 'running' and i not in self.live: self._go(i, o['args'])  # máy đã khởi động lại giữa chừng: chạy lại
        o.pop('args'); assert len(json.dumps(o, ensure_ascii=False)) <= LIMIT, 'kết quả quá dài'; return o

def of_judge(folder, n=None):
    """Hàng đợi cho bộ chấm thật. Mã tính theo nội dung file, nên file đổi mà giữ tên cũ vẫn được chấm lại."""
    import judge
    sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()[:16]
    class Q(Queue):
        def start(self, **a): return super().start(**a, seen=[sha(p) for p in [a['file'], a.get('compare'), *[x['file'] for x in a.get('parents') or []]] if p])
    return Q(folder, lambda seen, **a: judge.check_full(**a), n or judge.AT_ONCE)
