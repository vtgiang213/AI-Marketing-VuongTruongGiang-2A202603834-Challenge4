"""Nhận bản sửa theo từng đoạn. Không gọi model.
Agent trả về cả video, nhưng chỉ đoạn cần sửa được lấy từ bản mới; mọi frame còn lại lấy thẳng từ bản cũ, tiếng cũng vậy. Do đó bản sửa không thể làm hỏng phần khác.
Nếu cả video mới bị lệch màu thì đo độ lệch ở phần không cần sửa rồi chỉnh ngược lại cho đoạn được lấy. Làm trên YUV nên không qua bước đổi hệ màu nào."""
import re, subprocess, cv2, numpy as np, imageio_ffmpeg
FF = imageio_ffmpeg.get_ffmpeg_exe()
NEAR = .5    # giây; hai đoạn cần sửa cách nhau ít hơn mức này thì gộp, vì agent thường làm lại cả khúc. Giả định
MATCH = 2    # trên thang 255: chỉnh màu xong mà phần không sửa vẫn lệch hơn mức này thì không ghép

def zones(fix):
    """fix: {mục: [giây đầu, giây cuối]}. Trả về [{span, fix}] theo thời gian; None khi có mục không rõ giây."""
    if not fix or not all(x and x[1] > x[0] for x in fix.values()): return None
    out = []
    for c, (a, b) in sorted(fix.items(), key=lambda x: x[1]):
        if out and a - out[-1]['span'][1] <= NEAR: out[-1]['span'][1] = max(b, out[-1]['span'][1]); out[-1]['fix'].append(c)
        else: out.append(dict(span=[a, b], fix=[c]))
    return out

def info(p): c = cv2.VideoCapture(p); return int(c.get(3)), int(c.get(4)), c.get(5) or 25, int(c.get(7))
def frames(p, w, h):
    n = w * h; q = ((w + 1) // 2) * ((h + 1) // 2); r = subprocess.Popen([FF, '-v', 'error', '-i', p, '-map', '0:v:0', '-fps_mode', 'passthrough', '-pix_fmt', 'yuv420p', '-f', 'rawvideo', '-'], stdout=subprocess.PIPE)
    try:
        while len(b := r.stdout.read(n + 2 * q)) == n + 2 * q: yield np.frombuffer(b, np.uint8)
    finally: r.stdout.close(); r.kill(); r.wait()
def planes(x, w, h): n = w * h; W, H = (w + 1) // 2, (h + 1) // 2; return x[:n].reshape(h, w), x[n:n + W * H].reshape(H, W), x[n + W * H:].reshape(H, W)
inside = lambda k, f, L, pad=0: any(a - pad <= k / f < b + pad for a, b in L)

def match(old, new, skip):
    """Phép chỉnh màu đưa bản mới về bản cũ, đo ở phần ngoài skip. (ma trận hoặc None khi không cần, độ lệch trước, độ lệch sau)."""
    w, h, f, n = info(old); X, Y = [], []; step = max(1, n // 60)
    for k, (a, b) in enumerate(zip(frames(old, w, h), frames(new, w, h))):
        if k % step or inside(k, f, skip, .15): continue
        s = lambda x: np.stack([cv2.resize(p, (max(8, w // 16), max(8, h // 16)), interpolation=cv2.INTER_AREA).ravel() for p in planes(x, w, h)], 1).astype(np.float64)
        Y.append(s(a)); X.append(s(b))
    if not X: return None, None, None
    X, Y = np.concatenate(X), np.concatenate(Y); was = float(np.abs(X - Y).mean())
    if was < .5: return None, was, was  # chỉ là nén lại
    A = np.c_[X, np.ones(len(X))]; M = np.linalg.lstsq(np.r_[A, 30 * np.eye(4)], np.r_[Y, 30 * np.eye(4, 3)], rcond=None)[0]  # kéo nhẹ về "giữ nguyên" để video ít màu không ra phép chỉnh vô lý
    return M, was, float(np.abs(A @ M - Y).mean())

def usable(old, new):
    """Ghép được khi cùng khung hình, cùng nhịp và cùng số frame."""
    a, b = info(old), info(new); return a[:2] == b[:2] and abs(a[2] - b[2]) < .01 and a[3] == b[3] and a[3] > 0

def build(base, old, new, spans, skip, out):
    """base: bản đang dùng, nơi lấy mọi thứ khác. old: bản đã gửi cho agent, để đo lệch màu. spans: các đoạn lấy từ new. skip: mọi đoạn đã yêu cầu sửa."""
    w, h, f, n = info(base); M, was, now = match(old, new, skip)
    if now is not None and now > MATCH: raise ValueError(f'màu bản sửa lệch không đều, còn {now:.1f} trên 255')
    head = next((l for l in subprocess.run([FF, '-hide_banner', '-i', base], capture_output=True, text=True, encoding='utf-8', errors='replace').stderr.splitlines() if 'Video:' in l), ''); m = re.search(r'\b(bt709|smpte170m|bt470bg)\b', head); full = 'pc' if re.search(r'\(pc\b', head) else 'tv'
    # khai hệ màu của frame đưa vào; chỉ khai ở đầu ra thì ffmpeg tự đổi hệ màu và cả video lệch 3–4 mức
    tag = ['-colorspace', m[1], '-color_range', full] if m else []; mark = ['-x264-params', f'colormatrix={m[1]}:colorprim={m[1]}:transfer={"bt709" if m[1] == "bt709" else "smpte170m"}'] if m else []
    p = subprocess.Popen([FF, '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'yuv420p', *tag, '-s', f'{w}x{h}', '-r', f'{f:g}', '-i', '-', '-i', base, '-map', '0:v', '-map', '1:a?', '-c:a', 'copy', '-c:v', 'libx264', '-crf', '14', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', *tag, *mark, '-movflags', '+faststart', out], stdin=subprocess.PIPE)
    def fix(x):
        if M is None: return x
        y, u, v = [z.astype(np.float32) for z in planes(x, w, h)]; U, V = [cv2.resize(z, (w, h), interpolation=cv2.INTER_LINEAR) for z in (u, v)]; y2 = cv2.resize(y, u.shape[::-1], interpolation=cv2.INTER_AREA)
        mix = lambda a, b, c, k: np.clip(a * M[0, k] + b * M[1, k] + c * M[2, k] + M[3, k] + .5, 0, 255).astype(np.uint8).ravel(); return np.concatenate([mix(y, U, V, 0), mix(y2, u, v, 1), mix(y2, u, v, 2)])
    k = 0
    for k, (a, b) in enumerate(zip(frames(base, w, h), frames(new, w, h)), 1): p.stdin.write((fix(b) if inside(k - 1, f, spans) else a).tobytes())
    p.stdin.close(); assert p.wait() == 0 and k == n, f'ghép hỏng: {k}/{n} frame'
    return dict(shift=was and round(was, 2), after=now and round(now, 2))
