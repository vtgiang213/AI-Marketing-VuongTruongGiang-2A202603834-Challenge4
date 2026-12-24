"""Đo user phải chờ thêm bao lâu vì kiểm, bằng đồng hồ giả lập. Không gọi mạng, không tốn tiền.
  python simulate_timing.py [số lượt]
Thật: thời gian một lượt chấm, lấy mẫu từ các lượt chấm đã lưu của Challenge 3 (Gemini Helium, clip 3-4 giây). Luật điều phối là flow.py và campaign.py thật.
Giả định: tạo một clip mất 180 giây; hai lượt chấm có tốc độ như nhau; không tính ghép video và thời gian agent suy nghĩ."""
import glob, heapq, json, os, random, statistics, sys
import campaign as C, flow
RENDER, CLIPS = 180, 4
class Virtual:
    """Cùng ba hàm với flow.Threads nhưng thời gian là giả. Việc trả về dict có 'took' là số giây nó tốn."""
    def __init__(self, makers=4, checkers=4): self.t, self.free, self.h, self.k = 0., dict(generate=[0.] * makers, check=[0.] * checkers), [], 0
    def now(self): return self.t
    def start(self, j, work):
        r = dict(work()); a = max(self.t, heapq.heappop(self.free[j['do']])); b = a + r.pop('took', 1); heapq.heappush(self.free[j['do']], b); self.k += 1; heapq.heappush(self.h, (b, self.k, j, r, a))
    def next(self, most=None):
        if most is not None and self.h[0][0] > self.t + most: self.t += max(0, most); return None
        b, _, j, r, a = heapq.heappop(self.h); self.t = max(self.t, b); return j, r, a, b

def samples():
    """Giây của từng lượt chấm thật, clip ngắn."""
    H = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'evaluator', 'runs')
    return [json.load(open(p, encoding='utf-8'))['_run']['seconds'] for p in sorted(glob.glob(H + '/b7_*/or_helium*_1.json'))]

def shoot(R, S, bad=0, makers=4, checkers=4, slow=None):
    """Một video CLIPS clip chạy qua flow.run. bad: số clip hỏng ở lần tạo đầu. slow: số giây của một lượt chấm bị treo."""
    s = C.new(dict(name='v', checklist=[dict(id='chu', kind='text', question='q', expected='x')], nodes=[dict(id=f'clip{k + 1}', kind='video', prompt=f'P{k}') for k in range(CLIPS)]), 9e9, dict(video=1, image=1, asset=0)); hong = {f'clip{k + 1}' for k in R.sample(range(CLIPS), bad)}; n = [0]
    def make(s, j): return lambda: dict(ref='bad' if j['node'] in hong and j['why'] == 'tạo mới' else 'ok', took=RENDER)
    def check(s, j):
        n[0] += 1; took = slow if slow and n[0] == CLIPS else R.choice(S) + R.choice(S)
        return lambda: dict(results={c: dict(status='fail' if j['ref'] == 'bad' else 'pass', evidence='') for c in j['items']}, found=[], side=None, doubt=[], took=took)
    end = flow.run(s, make, check, engine=Virtual(makers, checkers)); return s, end

def after(R, S, makers, slots=3):
    """Cách so sánh: tạo hết các clip rồi mới bắt đầu kiểm."""
    f = [0.] * slots
    for _ in range(CLIPS): heapq.heapreplace(f, f[0] + R.choice(S) + R.choice(S))
    return max(f)

def main(n):
    R, S = random.Random(1), samples(); q = lambda L: (statistics.median(L), sorted(L)[int(.9 * len(L))]); show = lambda t, L: print(f'  {t:<52}{q(L)[0]:>5.0f}s {q(L)[1]:>7.0f}s')
    print(f'{len(S)} lượt chấm thật: giữa {statistics.median(S):.1f}s, dài nhất {max(S):.1f}s. {CLIPS} clip, mô phỏng {n} lần. Số giây user chờ thêm vì kiểm:\n  {"":<52} giữa  90% dưới')
    ex = lambda **k: [shoot(R, S, **k)[0]['runs'][-1]['extra'] for _ in range(n)]
    for m, t in ((CLIPS, 'Dream tạo cả 4 clip cùng lúc'), (2, 'Dream tạo 2 clip một lúc'), (1, 'Dream tạo từng clip một')):
        print(t); show('Cách cũ: tạo hết mới kiểm, 3 file một lúc', [after(R, S, m) for _ in range(n)]); show('Cách mới: clip nào xong kiểm ngay', ex(makers=m))
    print('Có 1 clip hỏng, phải tạo lại (tổng thời gian cả video, tạo 4 clip cùng lúc)')
    show('Cách cũ', [RENDER + after(R, S, 4) + RENDER + R.choice(S) + R.choice(S) for _ in range(n)]); show('Cách mới', [shoot(R, S, bad=1)[0]['runs'][-1]['total'] for _ in range(n)])
    s, e = shoot(R, S, slow=840); print(f"Một lượt chấm treo 14 phút: {e['do']}, chưa kiểm xong {e['late']}")
if __name__ == '__main__': main(int(sys.argv[1]) if len(sys.argv) > 1 else 2000)
