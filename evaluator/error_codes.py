"""Danh sách mã lỗi. Mỗi dòng: mã | tên lỗi | dấu hiệu nhìn thấy | khâu nghi gây ra | đề xuất. Chạy file này để xuất ../docs/error-codes.md"""
import os, re, evaluate as E
T = '''BR1-1|Missing element|Thiếu chủ thể, bối cảnh hoặc chi tiết brief yêu cầu|Prompt|Tách brief thành shot list, đối chiếu từng ý trước khi render
BR1-2|Wrong content|Có nhưng sai so với brief|Prompt|Sửa prompt của shot đó, regenerate shot
BR2-1|Style mismatch|Sai phong cách hình ảnh brief yêu cầu|Prompt|Thêm style reference
BR3-1|Copy error|Chữ sai, thiếu hoặc mất dấu so với copy|Typography|Dùng text overlay lấy nguyên văn từ copy, không để model vẽ chữ
BR3-2|Incomplete copy|Câu bị cụt, thiếu vế|Typography|Kiểm copy đầy đủ trước khi dựng
BR4-1|Action error|Sai hành động hoặc sai thứ tự|Prompt|Mỗi shot một hành động chính, regenerate shot
BR4-2|Camera error|Sai góc máy hoặc chuyển động máy|Prompt|Ghi rõ shot size và camera movement
BR5-1|Wrong duration|Lệch thời lượng brief|Editing|Trim hoặc chỉnh nhịp dựng
BR6-1|Script deviation|Lời đọc sai, thiếu so với kịch bản|Voice-over|Tạo lại đúng câu bị sai
BC1-1|Wrong logo|Logo sai hình, sai chữ so với file gốc|Reference|Ghép logo gốc ở bước compositing
BC1-2|Logo misuse|Sai màu, tỉ lệ hoặc khoảng trống theo guidelines|Compositing|Dùng logo lockup trong brand assets
BC2-1|Product mismatch|Sản phẩm khác ảnh gốc về hình, màu, chi tiết|Reference|Thêm product sheet nhiều góc
BC3-1|Off-brand color|Màu lệch mã màu brand|Color|Color grading theo mã màu trong guidelines
BC4-1|Wrong font|Sai font brand|Typography|Khóa font trong template chữ
BC5-1|Unsupported claim|Số liệu, ưu đãi không có trong brief|Brief|Chỉ lấy claim từ danh sách đã duyệt
BC6-1|Logo drift|Logo, tem đổi kiểu giữa các shot|Reference|Khóa một reference cho mọi shot, ghép logo gốc bằng tracking
BC6-2|Garbled product text|Chữ, số trên sản phẩm bị méo|Generation|Thay chữ gốc bằng tracking và compositing, hoặc inpainting
BC6-3|Product shape drift|Sản phẩm đổi hình dạng hoặc chi tiết|Reference|Thêm product sheet nhiều góc, regenerate shot
BC7-1|Brand mispronunciation|Đọc sai tên brand, sản phẩm|Voice-over|Thêm phiên âm vào lời đọc, tạo lại câu đó
BC8-1|Off-brand tone|Giọng, lời hoặc nhạc lệch tone of voice|Voice-over|Đổi giọng hoặc nhạc theo guidelines
Q1-1|Anatomy error|Mặt, tay, cơ thể biến dạng hoặc thừa thiếu|Generation|Regenerate shot, hoặc cutaway để tránh đoạn lỗi
Q2-1|Low image quality|Mờ, nhiễu, cháy sáng ngoài ý đồ|Generation|Regenerate ở chất lượng cao hơn, hoặc upscale
Q3-1|Weak composition|Bố cục rối, chủ thể không rõ|Prompt|Ghi rõ framing và chủ thể chính
Q4-1|Short hold time|Chữ hiện quá nhanh để đọc|Typography|Kéo dài hold time theo số từ
Q4-2|Low contrast|Chữ chìm vào nền|Typography|Thêm text backing hoặc đổi màu chữ
Q4-3|Text too small|Chữ quá nhỏ trên điện thoại|Typography|Đặt cỡ chữ tối thiểu trong template
Q5-1|Wardrobe discontinuity|Nhân vật đổi trang phục giữa các shot|Reference|Khóa character sheet gồm cả trang phục, giày
Q5-2|Prop discontinuity|Đạo cụ đổi màu, đổi chỗ hoặc đổi người cầm|Reference|Lập continuity sheet: ai cầm gì ở từng shot
Q5-3|Identity drift|Khuôn mặt, vóc dáng nhân vật thay đổi|Reference|Khóa character sheet
Q5-4|Object pop-in/out|Vật tự xuất hiện, biến mất hoặc biến dạng|Generation|Regenerate shot hoặc trim đoạn lỗi
Q5-5|Background drift|Bối cảnh, ánh sáng đổi vô lý|Generation|Dùng environment reference chung
Q6-1|Implausible motion|Chuyển động sai vật lý|Generation|Regenerate shot, hoặc cutaway
Q6-2|Flicker|Hình nhấp nháy, rung hạt|Generation|Deflicker, hoặc regenerate shot
Q7-1|Static footage|Gần như ảnh tĩnh ngoài ý đồ|Prompt|Thêm subject motion hoặc camera movement
Q8-1|Stray frame|Frame lạ chen giữa hai shot|Editing|Trim frame thừa
Q8-2|Jump cut|Hình nhảy đột ngột ngoài ý đồ|Editing|Chỉnh điểm cắt hoặc thêm cutaway
Q9-1|Missing audio|Mất tiếng|Audio mix|Xuất lại audio track
Q9-2|Loudness off-target|Âm lượng lệch mức brief|Audio mix|Loudness normalization theo LUFS trong brief
Q9-3|Unclear voice|Lời bị nhạc lấn hoặc rè|Audio mix|Ducking nhạc dưới lời đọc
Q10-1|Out of sync|Tiếng không khớp hình hoặc khẩu hình|Editing|Căn lại audio, hoặc làm lại lip-sync
CP1-1|Policy risk|Có thể vi phạm chính sách nền tảng|Brief|Người duyệt chính sách xem lại
CP2-1|Third-party mark|Dính logo, nhãn hiệu bên thứ ba|Prompt|Yêu cầu đồ không logo; bản đã xong thì inpainting xóa logo
CP3-1|Wrong specs|Sai aspect ratio, độ phân giải, định dạng|Export|Dùng đúng export preset của nền tảng
CP4-1|Outside safe zone|Chữ, logo bị giao diện che|Typography|Dời vào safe zone
CP5-1|Flashing risk|Nhấp nháy quá 3 lần mỗi giây|Editing|Giảm tần suất nhấp nháy'''
M = {x[0]: dict(zip(('name', 'sign', 'stage', 'fix'), x[1:])) for x in (l.split('|') for l in T.split('\n'))}
S = {'Brief': 'thông tin đầu vào', 'Prompt': 'câu lệnh cho từng shot', 'Reference': 'ảnh mẫu, brand assets', 'Generation': 'model tạo hình', 'Typography': 'chữ chèn lên video', 'Voice-over': 'lời đọc', 'Audio mix': 'trộn âm thanh', 'Color': 'chỉnh màu', 'Compositing': 'ghép lớp', 'Editing': 'dựng, cắt ghép', 'Export': 'xuất file'}
if __name__ == '__main__':
    R = E.rules(); miss = set(R) - {c.split('-')[0] for c in M}; assert not miss and {m['stage'] for m in M.values()} <= set(S), miss
    o = f'# Mã lỗi\n\n{len(M)} mã cho {len(R)} tiêu chí. Khâu gây ra chỉ là nghi vấn suy ra từ video. Muốn xác định chắc chắn thì phải xem trace của agent, hoặc sửa rồi render lại.\n\n## Các khâu\n' + ''.join(f'- **{k}**: {v}\n' for k, v in S.items()) + '\n## Danh sách\n| Mã | Lỗi | Dấu hiệu | Khâu nghi gây ra | Đề xuất |\n|---|---|---|---|---|\n' + ''.join(f"| {c} | {m['name']} | {m['sign']} | {m['stage']} | {m['fix']} |\n" for c, m in M.items())
    open(E.ROOT + '/docs/error-codes.md', 'w', encoding='utf-8').write(o); print(len(M), 'mã,', len(R), 'tiêu chí đủ')
