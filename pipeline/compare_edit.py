"""Kiểm bản video đã sửa so với bản gốc, chạy trên máy, không gọi model.
python compare_edit.py <gốc> <mới> <frame đầu> <frame cuối> <thư mục ảnh>
Trả về: chỗ được sửa nằm đâu, có đổi gì ngoài khoảng frame hay ngoài vùng sửa không, thời lượng, khung, fps, âm thanh."""
import sys, json, subprocess, numpy as np, cv2, imageio_ffmpeg
FF = imageio_ffmpeg.get_ffmpeg_exe()
def read(p):
    c = cv2.VideoCapture(p); L = []; fps = c.get(5)
    while True:
        ok, x = c.read()
        if not ok: return L, fps
        L.append(x)
def sound(p):
    b = subprocess.run([FF, '-v', 'error', '-i', p, '-vn', '-ac', '1', '-ar', '16000', '-f', 's16le', '-'], capture_output=True).stdout
    return np.frombuffer(b, np.int16).astype(np.float64)
def same_sound(a, b):
    n = min(len(a), len(b))
    if not n: return len(a) == len(b), 0, abs(len(a) - len(b)) / 16000
    k = min(n, 16000 * 8); X = np.fft.rfft(a[:k], 2 * k); Y = np.fft.rfft(b[:k], 2 * k); r = np.fft.irfft(Y * X.conj()); s = int(r.argmax()); s -= 2 * k * (s > k)  # lệch bao nhiêu mẫu
    u, v = (a[:n - abs(s)], b[abs(s):n]) if s >= 0 else (a[abs(s):n], b[:n - abs(s)]); c = float(np.corrcoef(u, v)[0, 1]) if u.std() and v.std() else 0.0
    return bool(c > .98 and abs(s) < 800), round(c, 4), round(s / 16000, 3)
def main(old, new, f0, f1, out):
    A, fa = read(old); B, fb = read(new); R = dict(frames=[len(A), len(B)], fps=[fa, fb], size=[A[0].shape[1::-1], B[0].shape[1::-1]], sound=same_sound(sound(old), sound(new)))
    if A[0].shape != B[0].shape: return dict(R, stop='khác khung hình')
    blur = lambda x: cv2.GaussianBlur(x, (0, 0), 2).astype(np.int16); D = [np.abs(blur(a) - blur(b)).max(2) for a, b in zip(A, B)]
    rest = [float(d.mean()) for i, d in enumerate(D) if not f0 <= i <= f1]; R['ngoai_khoang'] = dict(tb=round(np.mean(rest), 3), max=round(max(rest), 3), frame_max=[i for i in range(len(D)) if not f0 <= i <= f1][int(np.argmax(rest))])
    T = max(12, float(np.percentile(np.concatenate([d[::4, ::4].ravel() for i, d in enumerate(D) if not f0 <= i <= f1]), 99.99)) + 4); R['nguong'] = round(T, 1); box = {}
    for i, d in enumerate(D):
        m = cv2.morphologyEx((d > T).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((15, 15))); n, _, s, _ = cv2.connectedComponentsWithStats(m); L = [[int(v) for v in r] for r in s[1:] if r[4] >= 30]
        if L: box[i] = L
    R['co_doi'] = box; return R
if __name__ == '__main__': print(json.dumps(main(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5] if len(sys.argv) > 5 else None), ensure_ascii=False))
