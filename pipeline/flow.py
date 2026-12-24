"""Tạo và kiểm cùng lúc: clip nào tạo xong thì kiểm ngay, trong lúc clip khác còn đang tạo. Luật quyết định vẫn ở campaign.py, file này chỉ lo thứ tự và thời gian.

run() dừng khi: xong, cần người, hết tiền, hoặc bộ chấm quá chậm. Quá chậm = không còn file nào đang tạo và PATIENCE giây liền không có kết quả nào về.
Khi đó báo ngay cho user (late), không giao file chưa kiểm xong. Các lượt chấm đã gọi thì vẫn nhận nốt để không mất tiền, nhưng không làm thêm việc mới; chạy lại là đi tiếp."""
import queue, time
from concurrent.futures import ThreadPoolExecutor
import campaign as C
PATIENCE = 90  # giây; giả định ban đầu, chưa đo với user thật

class Threads:
    """Chạy thật. Bản giả lập trong do_luong.py có cùng ba hàm now, start, next."""
    now = staticmethod(time.time)
    def __init__(self, makers=4, checkers=4): self.q, self.pool = queue.Queue(), dict(generate=ThreadPoolExecutor(makers), check=ThreadPoolExecutor(checkers))
    def start(self, j, work):
        def go():
            t = self.now()
            try: r = work()
            except Exception as e: r = dict(error=f'{type(e).__name__}: {e}')
            self.q.put((j, r, t, self.now()))
        self.pool[j['do']].submit(go)
    def next(self, most=None):
        """(việc, kết quả, bắt đầu, kết thúc), hoặc None khi chờ quá most giây."""
        try: return self.q.get(timeout=None if most is None else max(0, most))
        except queue.Empty: return None

def apply(s, j, r):
    """Ghi kết quả một lượt kiểm vào chiến dịch."""
    C.checked(s, j, r['results'], r['found'], r['side'], r['doubt']); s['nodes'][j['node']]['versions'][j['version']].update({k: r[k] for k in ('sec', 'timing', 'measures', 'compared', 'parts', 'judged', 'missing') if k in r})

def union(L):
    """Tổng độ dài các khoảng [bắt đầu, kết thúc], phần chồng nhau chỉ tính một lần."""
    t, end = 0, float('-inf')
    for a, b in sorted(L): t += max(0, b - max(a, end)); end = max(end, b)
    return t

def run(s, make, check, save=lambda s: None, gate=lambda j: None, say=lambda *a: None, late=lambda L: None, engine=None, patience=PATIENCE):
    """make(s, việc), check(s, việc) trả về hàm không tham số để chạy ở luồng khác: make -> dict(ref=..., thêm...), check -> kết quả của judge.check_full. Trạng thái chỉ được sửa ở luồng gọi run.
    gate(việc) trả về các file phải duyệt trước, hoặc một việc phải làm bằng tay (dict có do), hoặc None. Trả về việc cuối; do='unfinished' khi có file tạo hoặc kiểm chưa xong."""
    E = engine or Threads(); s['late'] = []; s['flying'], live, broken, L, overdue = {}, {}, {}, [], []; t0 = quiet = E.now()
    def keep(): f = s.pop('flying'); save(s); s['flying'] = f  # việc đang chạy không lưu: tắt máy giữa chừng thì chạy lại từ đầu việc đó
    try:
        while True:
            end = None
            for j in C.jobs(s) if not overdue else ():
                if j['do'] == 'generate' and (w := gate(j)): end = w if isinstance(w, dict) else dict(do='approve', nodes=w); break
                if j['do'] not in ('generate', 'check'): end = j; break
                i = j['node']; g = j['do'] == 'generate'; c = C.price_of(s, i, j['fix']) if g and j.get('mode') != 'graft' else 0
                if g: j['made_from'] = {p: s['nodes'][p]['cur'] for p in s['nodes'][i]['parents']}  # ghi lúc bắt đầu, vì cha có thể đổi trong lúc đang tạo
                s['flying'][i] = dict(cost=c, fix=c if j['fix'] else 0); live[i] = j
                try: work = (make if g else check)(s, j)
                except Exception as e: work = lambda e=e: dict(error=f'{type(e).__name__}: {e}')  # file hỏng: chỉ mất việc này
                E.start(j, work)
            if not live: break
            idle = not any(j['do'] == 'generate' for j in live.values()); x = E.next(max(0, quiet + patience - E.now()) if idle and not overdue else None)
            if x is None: overdue = sorted(live); s['late'] = sorted({*s['late'], *overdue}); late(overdue); continue
            j, r, a, b = x; i = j['node']; del live[i]; quiet = E.now(); L.append((j['do'], a, b))
            if 'error' in r: broken[i] = dict(do=j['do'], why=r['error']); s['flying'][i] = dict(cost=0, fix=0); s['late'] = sorted({*s['late'], i}); say(j, r); keep(); continue  # để lại trong flying: lần chạy này không thử lại, và file con của nó phải chờ
            del s['flying'][i]; s['late'] = [k for k in s['late'] if k != i]
            if j['do'] == 'generate': C.made(s, j, r['ref']); s['nodes'][i]['versions'][-1].update({k: v for k, v in r.items() if k != 'ref'}, gen_sec=round(b - a, 1), prompt=j['prompt'], refs=j['refs'])
            else: apply(s, j, r)
            say(j, r); keep()
    finally: s.pop('flying', None)
    total = E.now() - t0; g = union([(a, b) for k, a, b in L if k == 'generate'])
    s.setdefault('runs', []).append(dict(total=round(total, 1), making=round(g, 1), extra=round(total - g, 1), checks=sum(k == 'check' for k, *_ in L), check_sum=round(sum(b - a for k, a, b in L if k == 'check'), 1), late=overdue, broken=broken)); save(s)
    if overdue or broken: return dict(do='unfinished', late=overdue, broken=broken, **({'then': end} if end and end['do'] in ('ask_human', 'stop', 'approve', 'send_request') else {}))
    return end
