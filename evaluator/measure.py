"""Phần chấm bằng code: đo thông số, tiếng, đứng hình, nhấp nháy, cut; xuất ảnh mỗi 0,5 giây.
Dùng: python check_video.py <video> <thư mục kết quả>"""
import sys, os, re, json, subprocess, cv2, numpy as np, imageio_ffmpeg
FF = imageio_ffmpeg.get_ffmpeg_exe()

def ffmpeg_log(args):
    return subprocess.run([FF, '-hide_banner', '-nostdin'] + args, capture_output=True, text=True, encoding='utf-8', errors='replace').stderr

def check(path, out):
    os.makedirs(out, exist_ok=True)
    name = os.path.splitext(os.path.basename(path))[0]
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS); w, h = int(cap.get(3)), int(cap.get(4))
    gray, stills, i, step = [], [], 0, max(1, round(fps * 0.5))
    while True:
        ok, f = cap.read()
        if not ok: break
        gray.append(cv2.cvtColor(cv2.resize(f, (160, max(2, round(160 * h / w)))), cv2.COLOR_BGR2GRAY).astype(np.float32))
        if i % step == 0:
            s = cv2.resize(f, (round(360 * w / h), 360) if w >= h else (270, round(270 * h / w)))
            s = cv2.copyMakeBorder(s, 24, 0, 0, 0, cv2.BORDER_CONSTANT); cv2.putText(s, f'{i / fps:.1f}s', (6, 18), 0, .6, (255, 255, 255), 1)
            stills.append(s)
        i += 1
    dur = i / fps
    d = np.array([np.abs(a - b).mean() for a, b in zip(gray, gray[1:])]); lum = np.array([g.mean() for g in gray])
    # đứng hình: khung liên tiếp gần như không đổi, dài từ 1 giây
    frozen, start = [], None
    for k, x in enumerate(np.append(d, 99)):
        if x < 0.15 and start is None: start = k
        elif x >= 0.15 and start is not None:
            if (k - start) / fps >= 1: frozen.append([round(start / fps, 1), round(k / fps, 1)])
            start = None
    # nhấp nháy: số cặp đổi sáng/tối >= 10% thang sáng trong 1 giây bất kỳ (gần đúng theo WCAG, tính trên toàn khung)
    ext, last, dirn = [], lum[0], 0
    for k, v in enumerate(lum):
        if abs(v - last) >= 25.5:
            nd = 1 if v > last else -1
            if nd != dirn: ext.append(k / fps); dirn = nd
            last = v
        elif (v - last) * dirn > 0: last = v
    flashes = max([sum(1 for t in ext if a <= t < a + 1) // 2 for a in ext] or [0])
    cuts = [round((k + 1) / fps, 1) for k in range(1, len(d) - 1) if d[k] > 18 and d[k] > 3 * np.median(d[max(0, k - 12):k + 13])]
    cuts = [c for k, c in enumerate(cuts) if k == 0 or c - cuts[k - 1] > 0.3]
    info = ffmpeg_log(['-i', path]); audio = 'Audio:' in info; a = {}
    if audio:
        log = ffmpeg_log(['-i', path, '-vn', '-af', 'silencedetect=n=-50dB:d=1,ebur128', '-f', 'null', '-'])
        m = re.findall(r'I:\s+(-?[\d.]+) LUFS', log); a['lufs'] = float(m[-1]) if m else None
        st = [round(max(0, float(x)), 1) for x in re.findall(r'silence_start: (-?[\d.]+)', log)]; en = [round(float(x), 1) for x in re.findall(r'silence_end: ([\d.]+)', log)]
        a['silent'] = [[s, en[k] if k < len(en) else round(dur, 1)] for k, s in enumerate(st)]
    r = dict(name=name, width=w, height=h, ratio=round(w / h, 3), fps=round(fps, 2), duration_s=round(dur, 1), size_mb=round(os.path.getsize(path) / 1e6, 1),
             bitrate_kbps=round(os.path.getsize(path) * 8 / dur / 1000), has_audio=audio, **a, frozen=frozen, max_flashes_per_s=flashes, cuts=cuts, motion_median=round(float(np.median(d)), 2))
    json.dump(r, open(f'{out}/{name}.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    cols = 4 if w >= h else 7; per = cols * (4 if w >= h else 2)
    for p in range(0, len(stills), per):
        g = stills[p:p + per]; g += [np.zeros_like(g[0])] * (-len(g) % cols)
        cv2.imwrite(f'{out}/{name}_{p // per + 1}.jpg', np.vstack([np.hstack(g[k:k + cols]) for k in range(0, len(g), cols)]), [1, 88])
    return r

if __name__ == '__main__': print(json.dumps(check(sys.argv[1], sys.argv[2]), ensure_ascii=False))
