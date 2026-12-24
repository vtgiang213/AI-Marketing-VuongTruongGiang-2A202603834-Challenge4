// AI judge bản chạy trên trang: Gemini Helium qua OpenRouter, dùng key của người thử. Key chỉ nằm trong ô nhập, không lưu, chỉ gửi tới openrouter.ai.
// Rút gọn từ judge.py và final_video.py: mỗi đoạn được hỏi hai lượt, lượt hai không biết lượt một nói gì. Hai lượt cùng thấy mới tính là lỗi.
(() => {
const URL_ = 'https://openrouter.ai/api/v1/chat/completions', MODEL = 'google/gemini-helium', PART = 8, MOI_DOAN = .035, MAX_MB = 20, T = text => ({type: 'text', text}), sleep = s => new Promise(r => setTimeout(r, s * 1000));
const Img = u => ({type: 'image_url', image_url: {url: u}}), seek = (v, t) => new Promise((ok, no) => { v.onseeked = () => { v.onseeked = null; ok(); }; v.onerror = () => no(Error('Không đọc được video.')); v.currentTime = t; });
const estimate = (sec, mode) => mode === 'video' ? .1 + sec * .0005 : (Math.ceil(sec / PART) + 1) * MOI_DOAN;  // mức video là ước tính, chưa có số đo
const dataURL = b => new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(String(r.result).replace(/^data:[^;,]*/, 'data:' + (/^video\//.test(b.type) ? b.type : 'video/mp4'))); r.onerror = () => no(Error('Không đọc được file video.')); r.readAsDataURL(b); });

function parts(S, fps) {
  const most = PART * fps, out = []; let a = 0, b = 0;
  for (const [x, y] of S.shots) { if (y - a <= most) { b = y; continue; } if (b > a) out.push([a, b]); a = x; b = y; if (y - x > most) { const k = Math.ceil((y - x) / most); for (let i = 0; i < k; i++) out.push([x + Math.round((y - x) * i / k), x + Math.round((y - x) * (i + 1) / k)]); a = b = y; } }
  if (b > a) out.push([a, b]); return out.map(([x, y]) => [x / fps, y / fps]);
}
async function call(key, content, bill) {
  if (bill.usd > bill.cap) throw Error(`Đã dừng vì vượt mức dự tính, đã tốn ${bill.usd.toFixed(3)} USD.`);
  let last = '';
  for (let k = 0; k < 3; k++) {
    const r = await fetch(URL_, {method: 'POST', headers: {Authorization: 'Bearer ' + key, 'Content-Type': 'application/json'}, body: JSON.stringify({model: MODEL, max_tokens: 10000, reasoning: {effort: 'medium'}, usage: {include: true}, provider: {max_price: {prompt: .75, completion: 3.75}}, service_tier: 'flex', messages: [{role: 'user', content}]})}), j = await r.json().catch(() => ({}));
    if (r.status === 401) throw Error('OpenRouter không nhận key này.'); if (r.status === 402) throw Error('Key này không đủ số dư trên OpenRouter. Mức xem cả video cần số dư từ 1 USD.');
    bill.usd += (j.usage || {}).cost || 0; if (j.error || !r.ok) { last = (j.error || {}).message || 'HTTP ' + r.status; await sleep(4 * 2 ** k); continue; }
    const s = ((j.choices || [])[0] || {message: {}}).message.content || ''; try { return JSON.parse(s.slice(s.indexOf('{'), s.lastIndexOf('}') + 1)); } catch (e) { last = 'câu trả lời không đúng dạng'; }
  }
  throw Error('AI judge chưa trả lời được: ' + last);
}
const RET1 = '{"results": [{"id": "...", "seen": "...", "status": "pass|fail|unsure|na", "evidence": "...", "t": null}], "other": [{"code": "mã", "wrong": "...", "right": "...", "t": null}]}';
const ask1 = (what, items, scan) => T(`${what} Không ai cho bạn biết file tốt hay xấu.\n${JSON.stringify(items, null, 1)}\n\nVới mỗi mục, ghi vào seen điều nhìn thấy trước (đếm, chép nguyên văn chữ, tả màu), rồi mới so với expected.\nstatus: "pass" khi khớp; "fail" khi thấy rõ là khác; "unsure" khi có thấy nhưng quá nhỏ, mờ hoặc bị khuất; "na" khi chi tiết đó không xuất hiện.\nVới chữ: so từng ký tự, cả dấu và số. Chỉ "pass" khi đúng ở mọi giây; nếu "fail" thì ghi giây bắt đầu sai vào t. evidence viết một câu tiếng Việt ngắn, nêu rõ vật nào sai và sai thế nào; hình dán trên xe gọi là decal.${scan ? '\n\nSau đó tìm lỗi KHÁC, không trùng các mục trên, theo tiêu chí:\n' + Object.entries(TIEU_CHI).map(([k, [a, b]]) => `- ${k}: báo khi ${a}; không báo khi ${b}`).join('\n') + '\nChỉ ghi vào "other" lỗi chỉ ra được bằng hình cụ thể. Không có thì để rỗng. wrong là câu tả lỗi đang thấy, right là câu tả nếu không có lỗi, cả hai bằng tiếng Việt.' : ''}\n\nChỉ trả về một khối JSON: ${RET1}`);
async function twice(key, pics, what, items, scan, bill) {
  const j = await call(key, [...pics, ask1(what, items, scan)], bill), by = Object.fromEntries(items.map(x => [x.id, x])), C = [];
  for (const r of Array.isArray(j.results) ? j.results : []) if (by[r.id] && (r.status === 'fail' || r.status === 'unsure')) C.push({good: by[r.id].expected, bad: r.evidence || r.seen, t: r.t, first: r.status});
  for (const r of scan && Array.isArray(j.other) ? j.other : []) if (r && r.wrong && r.right) C.push({good: r.right, bad: r.wrong, t: r.t, first: 'fail', code: r.code});
  const done = new Set((Array.isArray(j.results) ? j.results : []).map(r => r.id)), lost = items.filter(x => !done.has(x.id)).map(x => ({good: x.expected, bad: 'AI chưa trả lời mục này: ' + x.expected, sure: false})); if (!C.length) return lost;
  const flip = C.map(() => Math.random() < .5), k = await call(key, [...pics, T('Chỉ dựa vào các hình trên, chọn câu đúng cho từng mục. "a" hoặc "b" khi chỉ một câu đúng; "both" khi cả hai đều đúng; null khi không kết luận được.\n' + C.map((x, i) => `- m${i + 1}: a) ${flip[i] ? x.bad : x.good}  b) ${flip[i] ? x.good : x.bad}`).join('\n') + '\nChỉ trả về một khối JSON: {"choose": {"m1": "a|b|both|null"}}')], bill);
  return [...lost, ...C.flatMap((x, i) => { const p = (k.choose || {})['m' + (i + 1)], bad = p === (flip[i] ? 'a' : 'b'), good = p === (flip[i] ? 'b' : 'a'); return good && x.first !== 'fail' ? [] : [{...x, sure: bad && x.first === 'fail'}]; })];
}
async function judge(key, v, S, wants, mode, tick) {
  const el = document.createElement('video'); el.muted = true; el.preload = 'auto'; el.src = v.src; await new Promise((ok, no) => { el.onloadeddata = ok; el.onerror = () => no(Error('Không đọc được video.')); });
  const c = document.createElement('canvas'), x = c.getContext('2d'), k = Math.min(1, 1100 / Math.max(v.w, v.h)); c.width = v.w * k; c.height = v.h * k; const shot = async t => { await seek(el, Math.min(v.sec - .02, t)); x.drawImage(el, 0, 0, c.width, c.height); return c.toDataURL('image/jpeg', .9); };
  const P = parts(S, v.fps), bill = {usd: 0, cap: 2.5 * estimate(v.sec, mode)}, items = wants.map((w, i) => ({id: 'yc' + (i + 1), question: 'Video có đúng như sau không, nếu chi tiết này xuất hiện?', expected: w})), jobs = [];
  if (mode === 'video') {
    const f = await (await fetch(v.src)).blob(); if (f.size > MAX_MB * 1048576) throw Error(`File nặng ${Math.round(f.size / 1048576)} MB, quá mức ${MAX_MB} MB. Bạn chọn mức xem frame hoặc nén video lại.`);
    const pics = [{type: 'video_url', video_url: {url: await dataURL(f)}}]; jobs.push(() => twice(key, pics, 'Xem cả video và kiểm theo từng mục, chú ý cả chuyển động.', items, true, bill));
  } else for (const [a, b] of P) {
    const n = Math.max(8, Math.min(16, Math.ceil(2 * (b - a)))), at = Array.from({length: n}, (_, i) => a + (b - a) * (i + .5) / n); S.shots.forEach(([p, q]) => { const m = (p + q) / 2 / v.fps; if (m >= a && m < b && !at.some(t => t * v.fps >= p && t * v.fps < q)) at.push(m); }); at.sort((p, q) => p - q);  // shot ngắn nào cũng phải có ít nhất một frame
    const pics = [T('File là video, gửi dưới dạng các frame theo thứ tự thời gian. Giây ghi trước mỗi frame; t lấy theo giây này.')]; for (const t of at) pics.push(T(`Giây ${t.toFixed(2)}:`), Img(await shot(t))); jobs.push(() => twice(key, pics, 'Kiểm các frame trên theo từng mục.', items, true, bill));
  }
  if (S.shots.length > 1) { const pics = [T('Mỗi ảnh là một shot của cùng một video, theo thứ tự thời gian.')]; for (const [p, q] of S.shots.slice(0, 16)) { const t = (p + q) / 2 / v.fps; pics.push(T(`Shot ở giây ${t.toFixed(2)}:`), Img(await shot(t))); } jobs.push(() => twice(key, pics, 'So các shot với nhau theo từng mục.', GIUA_SHOT.map(y => ({...y, question: y.question.replace('nhiều ô', 'nhiều shot')})), false, bill)); }
  let n = 0; const all = await Promise.allSettled(jobs.map(async f => { const r = await f(); tick(++n, jobs.length); return r; })), ok = all.filter(r => r.status === 'fulfilled').flatMap(r => r.value), bad = all.filter(r => r.status === 'rejected').map(r => r.reason.message);
  const seen = new Set(), uniq = ok.filter(y => { const k = String(y.bad).toLowerCase() + '|' + y.t; return !seen.has(k) && seen.add(k); });
  if (bad.length === all.length) throw Error(bad[0]); return {found: uniq.map(y => ({...y, t: y.t == null || !isFinite(+y.t) ? null : +y.t})).sort((p, q) => (q.sure - p.sure) || (p.t ?? 1e9) - (q.t ?? 1e9)), usd: bill.usd, lost: bad};
}
window.AI = {judge, estimate, parts, MODEL};
})();
