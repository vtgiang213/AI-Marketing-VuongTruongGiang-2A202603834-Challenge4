// Phần đo bằng code của pipeline, chạy trong trình duyệt. Không gọi AI, không gửi video đi đâu. Ngưỡng giống final_video.py.
(() => {
const CUT = 25, FLASH = .1, DRIFT = 2, LOCAL = 14, MAX = 120, $ = i => document.getElementById(i), so = x => x.toFixed(2).replace('.', ','), wait = (o, e) => new Promise((ok, no) => { o.addEventListener(e, ok, {once: true}); o.addEventListener('error', () => no(Error('Trình duyệt không mở được video này. Bạn thử file MP4 (H.264).')), {once: true}); });
let F = [null, null], busy = false;

async function read(src, tick) {
  const v = document.createElement('video'); v.muted = true; v.playsInline = true; v.preload = 'auto'; v.src = src; v.className = 'dang-doc'; $('thu-kq').append(v); v.load(); await wait(v, 'loadeddata');  // phải hiện trên trang, nếu không trình duyệt tạm dừng video
  if (!v.requestVideoFrameCallback) throw Error('Trình duyệt này chưa hỗ trợ đọc từng frame. Bạn mở trang bằng Chrome hoặc Edge.');
  if (v.duration > MAX) throw Error(`Video dài ${Math.round(v.duration)} giây. Bản thử trên trang nhận tối đa ${MAX} giây.`);
  const w = v.videoWidth, h = v.videoHeight, S = [[64, 36], [Math.max(8, w >> 4), Math.max(8, h >> 4)]].map(([a, b]) => { const c = document.createElement('canvas'); c.width = a; c.height = b; const x = c.getContext('2d', {willReadFrequently: true}); x.imageSmoothingQuality = 'high'; return [x, a, b]; });
  const grab = () => S.map(([x, a, b]) => { x.drawImage(v, 0, 0, a, b); const d = x.getImageData(0, 0, a, b).data, o = new Uint8Array(a * b * 3); for (let i = 0, j = 0; i < d.length; i += 4) { o[j++] = d[i]; o[j++] = d[i + 1]; o[j++] = d[i + 2]; } return o; });
  const got = new Map(); let stop = false;
  let last = performance.now(); const each = (n, m) => { last = performance.now(); got.set(m.mediaTime, grab()); tick(m.mediaTime / v.duration); if (!stop) v.requestVideoFrameCallback(each); };
  v.requestVideoFrameCallback(each); const end = wait(v, 'ended'), dog = setInterval(() => { if (!v.ended && !document.hidden && (v.paused || performance.now() - last > 3000)) { v.scrollIntoView({block: 'nearest'}); v.play().catch(() => {}); } }, 500); try { await v.play().catch(() => {}); await end; } finally { stop = true; clearInterval(dog); }
  const T = [...got.keys()].sort((a, b) => a - b), D = T.slice(1).map((t, i) => t - T[i]).filter(x => x > .001).sort((a, b) => a - b); if (D.length < 3) throw Error('Không đọc được frame nào. Bạn giữ tab này đang mở rồi thử lại.');
  const fps = [23.976, 24, 25, 29.97, 30, 50, 59.94, 60].reduce((a, b) => Math.abs(b - 1 / D[D.length >> 2]) < Math.abs(a - 1 / D[D.length >> 2]) ? b : a), n = Math.max(1, Math.round(v.duration * fps)), L = Array(n).fill(null); let miss = 0;
  for (const t of T) { const k = Math.round(t * fps); if (k < n) L[k] = got.get(t); }
  while (L.length && !L[L.length - 1] && L.length > Math.round(T[T.length - 1] * fps) + 1) L.pop();
  for (let k = 0; k < L.length; k++) if (!L[k]) { v.currentTime = Math.min(v.duration, (k + .5) / fps); await wait(v, 'seeked'); L[k] = grab(); miss++; }  // máy chậm bỏ sót frame thì tua lại đọc bù
  v.remove(); return {src, w, h, fps, n: L.length, sec: v.duration, L, miss};
}
const diff = (a, b) => { let s = 0; for (let i = 0; i < a.length; i++) s += Math.abs(a[i] - b[i]); return s / a.length; };
function scan(v) {
  const f = v.fps, cut = [0], dark = v.L.map(([a]) => { let m = 0, q = 0; for (const x of a) { m += x; q += x * x; } m /= a.length; return m < 8 && Math.sqrt(q / a.length - m * m) < 6; });
  for (let k = 1; k < v.n; k++) if (diff(v.L[k][0], v.L[k - 1][0]) > CUT) cut.push(k); cut.push(v.n);
  const shots = cut.slice(1).map((b, i) => [cut[i], b]), black = []; dark.forEach((d, k) => { if (d && !dark[k - 1]) black.push([k, k]); if (d) black[black.length - 1][1] = k + 1; });
  const bad = black.filter(([a, b]) => a > 0 && b < v.n - .5 * f).map(([a, b]) => ({t: [a / f, b / f], s: `${b - a} frame đen ở giữa video`}));
  for (let i = 1; i < shots.length - 1; i++) { const [a, b] = shots[i], p = shots[i - 1], q = shots[i + 1]; if (b - a <= Math.max(1, FLASH * f) && Math.min(p[1] - p[0], q[1] - q[0]) >= .3 * f && !black.some(([x, y]) => x <= a && a < y)) bad.push({t: [a / f, b / f], s: `${b - a} frame lạ loé lên giữa hai shot`}); }
  return {shots, bad: bad.sort((a, b) => a.t[0] - b.t[0])};
}
function match(X, Y) {  // phép chỉnh màu tuyến tính đưa Y về X, giống graft.py
  const A = Array.from({length: 4}, (_, i) => Array.from({length: 7}, (_, j) => i === j || j - 4 === i ? 30 * 30 : 0));
  X.forEach((x, k) => { const y = Y[k]; for (let i = 0; i < x.length; i += 21) { const v = [y[i], y[i + 1], y[i + 2], 1]; for (let p = 0; p < 4; p++) { for (let q = 0; q < 4; q++) A[p][q] += v[p] * v[q]; for (let q = 0; q < 3; q++) A[p][4 + q] += v[p] * x[i + q]; } } });
  for (let p = 0; p < 4; p++) { let m = p; for (let i = p; i < 4; i++) if (Math.abs(A[i][p]) > Math.abs(A[m][p])) m = i; [A[p], A[m]] = [A[m], A[p]]; const d = A[p][p]; for (let q = p; q < 7; q++) A[p][q] /= d; for (let i = 0; i < 4; i++) if (i !== p) { const g = A[i][p]; for (let q = p; q < 7; q++) A[i][q] -= g * A[p][q]; } }
  return y => { const o = new Float32Array(y.length); for (let i = 0; i < y.length; i += 3) for (let c = 0; c < 3; c++) o[i + c] = y[i] * A[0][4 + c] + y[i + 1] * A[1][4 + c] + y[i + 2] * A[2][4 + c] + A[3][4 + c]; return o; };
}
function compare(a, b) {
  const out = []; if (a.w !== b.w || a.h !== b.h) return {fatal: `Khung hình đổi từ ${a.w}×${a.h} sang ${b.w}×${b.h}, nên không so được từng frame.`, out};
  if (Math.abs(a.n / a.fps - b.n / b.fps) > .1) out.push(`Thời lượng hình đổi từ ${so(a.n / a.fps)} sang ${so(b.n / b.fps)} giây.`);
  const n = Math.min(a.n, b.n), W = Math.max(8, a.w >> 4), M = [], P = [];
  const Y = Array.from({length: n}, (_, k) => [k, k - 1, k + 1, k - 2, k + 2].filter(q => q >= 0 && q < n).map(q => b.L[q][1]).reduce((p, q) => diff(a.L[k][1], q) < diff(a.L[k][1], p) - .05 ? q : p));  // trình duyệt có thể lệch một, hai frame
  Y.forEach((y, k) => M.push(diff(a.L[k][1], y))); const drift = [...M].sort((x, y) => x - y)[n >> 1], calm = [...M.keys()].filter(k => M[k] <= drift), fix = drift > DRIFT ? match(calm.map(k => a.L[k][1]), calm.map(k => Y[k])) : y => y, ch = [];
  Y.forEach((y0, k) => { const x = a.L[k][1], y = fix(y0), g = new Float32Array(x.length / 3); let p = 0, s = 0; for (let i = 0; i < g.length; i++) s += g[i] = (Math.abs(x[3 * i] - y[3 * i]) + Math.abs(x[3 * i + 1] - y[3 * i + 1]) + Math.abs(x[3 * i + 2] - y[3 * i + 2])) / 3; for (let i = 0; i + W + 1 < g.length; i++) if ((i + 1) % W) p = Math.max(p, (g[i] + g[i + 1] + g[i + W] + g[i + W + 1]) / 4); P.push(p - Math.min(drift, DRIFT)); });
  P.forEach((p, k) => { if (p > LOCAL) { const l = ch[ch.length - 1]; if (l && k - l[1] <= .5 * a.fps) l[1] = k + 1; else ch.push([k, k + 1]); } });
  if (drift > DRIFT) out.push(`Màu hoặc độ sáng của cả video bị lệch, trung bình ${drift.toFixed(1).replace('.', ',')} trên 255.`);
  return {out, drift, spans: ch.filter(([x, y]) => y - x >= 3).map(([x, y]) => [x / a.fps, y / a.fps])};
}
window.THU = {read, scan, compare};

function line(v, S, spans) { const bar = document.createElement('div'); bar.className = 'duong shot'; const put = (a, b, c) => { const i = document.createElement('i'); i.className = c; i.style.left = a / v.sec * 100 + '%'; i.style.width = (b - a) / v.sec * 100 + '%'; bar.append(i); }; S.shots.forEach(([a, b], k) => put(a / v.fps, b / v.fps, 's' + k % 2)); (spans || []).forEach(([a, b]) => put(a, b, 'doi')); S.bad.forEach(x => put(...x.t, 'xau')); return bar; }
function show(R, C) {
  const box = $('thu-kq'); box.textContent = '';
  R.forEach((v, i) => { if (!v) return; const S = scan(v), d = document.createElement('div'), h = document.createElement('h3'), p = document.createElement('p'), vid = document.createElement('video'), right = document.createElement('div'), nut = document.createElement('div'); d.className = 'thu-mot'; nut.className = 'nut'; h.textContent = i ? 'Bản đã sửa' : 'Bản gốc'; Object.assign(vid, {src: v.src, muted: true, controls: true, playsInline: true});
    p.textContent = `${S.shots.length} shot, ${v.n} frame, ${so(v.n / v.fps)} giây, ${v.w}×${v.h}. ` + (S.bad.length ? `Tìm thấy ${S.bad.length} chỗ cần xem:` : 'Không thấy frame lạ hay đoạn đen ở giữa video.');
    const go = (t, s, c) => { const b = document.createElement('button'); b.type = 'button'; b.textContent = s; b.className = c; b.onclick = () => { box.querySelectorAll('video').forEach(x => { x.pause(); x.currentTime = t + .5 / v.fps; }); }; nut.append(b); };
    S.bad.forEach(x => go(x.t[0], `Giây ${so(x.t[0])}: ${x.s}`, 'xau')); if (i && C.spans) C.spans.forEach(([a, b]) => go((a + b) / 2, `Giây ${so(a)}–${so(b)}: hình bị đổi`, 'doi'));
    right.append(h, p, line(v, S, i ? C.spans : null), nut); if (i) { const q = document.createElement('p'); q.className = 'thu-so'; q.textContent = [C.fatal, ...C.out].filter(Boolean).join(' ') || `Màu ngoài các đoạn bị đổi vẫn giữ nguyên, lệch ${C.drift.toFixed(1).replace('.', ',')} trên 255.`; right.insertBefore(q, right.children[2]); }
    d.append(vid, right); box.append(d); });
}
function showAI(r, v) {  // AI judge chấm bản mới nhất người thử đưa vào
  const box = document.createElement('div'), h = document.createElement('h3'), ul = document.createElement('ul'); box.style.marginTop = '28px'; ul.className = 'ai'; h.textContent = r.found.length ? `AI judge thấy ${r.found.filter(x => x.sure).length} lỗi, ${r.found.filter(x => !x.sure).length} chỗ chưa chắc` : 'AI judge không thấy lỗi nào';
  r.found.forEach(x => { const li = document.createElement('li'), b = document.createElement('b'); li.className = x.sure ? '' : 'ngo'; b.textContent = x.sure ? 'Lỗi: ' : 'Chưa chắc: '; li.append(b, String(x.bad || '')); if (x.t != null) { const g = document.createElement('button'); g.type = 'button'; g.textContent = `giây ${so(x.t)}`; g.onclick = () => document.querySelectorAll('#thu-kq video').forEach(y => { y.pause(); y.currentTime = x.t; }); li.append(' ', g); } ul.append(li); });
  box.append(h, ul); $('thu-kq').append(box);
}
async function run(src) {
  if (busy) return; const mode = document.querySelector('[name=thu-muc]:checked').value, ai = mode !== 'code', key = $('thu-key').value.trim(); if (ai && !key) { $('thu-tt').textContent = 'Bạn nhập OpenRouter key, hoặc chọn mức chỉ đo bằng code.'; return; }
  busy = true; const st = $('thu-tt'), R = []; $('thu-kq').textContent = ''; document.querySelectorAll('#thu button,#thu input,#thu textarea').forEach(x => x.disabled = true);
  try { for (let i = 0; i < src.length; i++) R.push(await read(src[i], x => { st.textContent = `Đang đọc ${src.length > 1 ? (i ? 'bản đã sửa' : 'bản gốc') : 'video'}: ${Math.round(x * 100)}%. Bạn giữ tab này đang mở.`; })); show(R, R[1] ? compare(R[0], R[1]) : {}); st.textContent = 'Xong phần đo bằng code. Chọn một mức AI để kiểm thêm chữ, logo và sản phẩm.';
    if (ai) { const v = R[R.length - 1], say = (n, m) => { st.textContent = `AI judge đang xem ${R[1] ? 'bản đã sửa' : 'video'}: xong ${n}/${m} phần. Thường mất 1–2 phút.`; }; say(0, '…'); const r = await AI.judge(key, v, scan(v), $('thu-yc').value.split('\n').map(x => x.trim()).filter(Boolean).slice(0, 10), mode, say); showAI(r, v); st.textContent = `Xong. AI judge tốn ${r.usd.toFixed(3).replace('.', ',')} USD.` + (r.lost.length ? ` Còn ${r.lost.length} phần chưa kiểm được: ${r.lost[0]}` : ''); } }
  catch (e) { if (e.name === 'SecurityError') e = Error('Trang đang mở trực tiếp từ file nên trình duyệt chặn đọc video mẫu. Bạn mở trang bằng link web.'); document.querySelectorAll('.dang-doc').forEach(x => x.remove()); st.textContent = e.message; } finally { busy = false; document.querySelectorAll('#thu button,#thu input,#thu textarea').forEach(x => x.disabled = false); }
}
[0, 1].forEach(i => $('thu-' + i).addEventListener('change', e => { if (F[i]) URL.revokeObjectURL(F[i]); F[i] = e.target.files[0] ? URL.createObjectURL(e.target.files[0]) : null; }));
const usd = x => x.toFixed(2).replace('.', ','), price = sec => { const s = Math.round(sec), hi = AI.estimate(sec, 'video'); $('gia-frame').textContent = `Khoảng ${usd(AI.estimate(sec, 'frame'))} USD cho video ${s} giây này. Chạy thật một lần: 0,12 USD cho video 19 giây.`; $('gia-video').textContent = `Ước tính ${usd(hi / 2)}–${usd(hi)} USD cho video ${s} giây này, chưa có số đo thật. Key cần số dư từ 1 USD.`; };
document.querySelectorAll('[name=thu-muc]').forEach(x => x.onchange = () => $('thu-o-ai').hidden = document.querySelector('[name=thu-muc]:checked').value === 'code');
[0, 1].forEach(i => $('thu-' + i).addEventListener('change', () => { const u = F[1] || F[0]; if (!u) return; const v = document.createElement('video'); v.preload = 'metadata'; v.onloadedmetadata = () => price(v.duration); v.src = u; }));
$('thu-chay').onclick = () => F[0] ? run(F.filter(Boolean)) : $('thu-tt').textContent = 'Bạn chọn video cần kiểm trước.';
$('thu-mau').onclick = () => { price(19); if (!$('thu-yc').value) $('thu-yc').value = 'Decal vàng ở đuôi xe ghi 1555\nBiển số vàng ở đuôi xe ghi GREEN SM\nXe taxi màu xanh ngọc'; run(['assets/truoc.mp4', 'assets/dream_sua_1.mp4']); };
})();
