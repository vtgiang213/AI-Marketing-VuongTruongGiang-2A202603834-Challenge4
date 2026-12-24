# Luật chấm cho 29 tiêu chí

Mã và nguồn [n] theo [criteria.md](criteria.md).

Thuật ngữ được thống nhất sau khi chấm, nội dung luật không đổi.

## Hai mức

Câu hỏi để phân mức: **máy có chắc không?** Chắc thì chặn, không chắc thì hỏi người.

| Mức | Khi nào | Bộ chấm làm gì |
|---|---|---|
| **Chặn** | Đối chiếu được với brief, file gốc, quy định bắt buộc hoặc số đo | Nêu lỗi, giây, căn cứ và khâu nghi ngờ |
| **Cảnh báo** | Có dấu hiệu cụ thể, nhưng cần mắt hoặc tai người mới chắc | Chỉ đúng giây cần xem và câu cần trả lời |

Không nêu được nó trái với điều gì thì **không báo**.

**Cảnh báo bắt buộc xác nhận:** với brand, nội dung nhạy cảm và bản quyền, người dùng phải chọn "đúng" hoặc "sai" thì mới được đăng, vì sai ở đây gây rủi ro lớn. Cảnh báo thường thì có thể bỏ qua.

## Luật chung
1. **Báo thì phải nêu căn cứ:** câu trong brief hoặc guidelines, quy định, số đo, hoặc hỏng hóc cụ thể. "Trông hơi lạ" không phải căn cứ.
2. **Không kết luận từ một frame.** Với chuyển động và transition, AI xem cả chuỗi frame trước và sau.
3. **Chặn khi hai cách đọc khớp nhau.** Ví dụ OCR và AI cùng đọc ra chữ sai. Nếu lệch nhau thì chỉ cảnh báo.
4. **Người chốt cảnh báo ở tốc độ thường, có bật tiếng.** Người xác nhận là lỗi thì video thành Not ready, người thấy ổn thì bỏ cảnh báo.
5. **Thiếu dữ liệu để đối chiếu** (không có brief, không có ảnh sản phẩm) thì ghi "chưa chấm được", không tính là Pass.
6. **Đọc ý đồ sáng tạo trước khi chấm.** Ghi một câu: video đang nhại, bắt trend hay theo phong cách nào. Chi tiết phục vụ ý đồ đó thì không báo. Brief không nêu ý đồ thì hỏi người làm trước, không tự đoán.
7. **Ý đồ không bỏ qua được điều cấm.** Brief hoặc guidelines cấm rõ điều gì thì vẫn phải hỏi người xác nhận, kể cả khi video cố ý.

## Kết luận cho video

| Kết quả | Khi nào |
|---|---|
| **Not ready** | Có ít nhất một lỗi Chặn, hoặc người đã xác nhận một cảnh báo là lỗi |
| **Needs review** | Không có lỗi Chặn, còn cảnh báo chưa xử lý hoặc mục chưa chấm được. Cảnh báo thường được xử lý bằng cách xem hoặc bỏ qua, cảnh báo bắt buộc thì phải xác nhận |
| **Publish-ready (đề xuất)** | Không có lỗi Chặn, mọi cảnh báo đã xử lý, và người đã xem một lượt có tiếng |

Lượt xem đó trả lời 4 tiêu chí máy không tự chấm được: Q3, Q6, Q10, BC8.

## Brief adherence

| Mã | Mức cao nhất | Báo khi | Không báo khi |
|---|---|---|---|
| BR1 Content match | Cảnh báo | Một ý ghi trong brief không thấy ở frame nào | Video có thêm chi tiết phụ mà brief không cấm |
| BR2 Style match | Cảnh báo | Phong cách khác hẳn tên phong cách trong brief | Brief không nêu phong cách |
| BR3 Copy accuracy | **Chặn** | Thừa, thiếu, sai ký tự hoặc dấu so với brief | Chữ đang chạy hiệu ứng vào hoặc ra |
| BR4 Action & camera movement | Cảnh báo | Thiếu hoặc sai thứ tự hành động brief yêu cầu | Khác nhịp nhưng đủ hành động |
| BR5 Duration | **Chặn** | Vượt mức cứng brief ghi rõ, ví dụ "tối đa 15 giây" hoặc suất quảng cáo cố định. Brief chỉ ghi thời lượng mong muốn thì lệch quá 0,5 giây chỉ cảnh báo | Brief không ghi thời lượng |
| BR6 Voice-over script | Cảnh báo | Bản chép lời khác lời thoại được giao | Chỉ khác dấu câu |

## Brand consistency

| Mã | Mức cao nhất | Báo khi | Không báo khi |
|---|---|---|---|
| BC1 Logo usage | **Chặn** | Logo chèn phẳng sai hình, sai màu, bị kéo méo so với file gốc, hoặc thiếu khi brief yêu cầu. Logo trên vật thể (cốc, áo) thì cảnh báo, bắt buộc xác nhận | Logo nghiêng theo góc máy, đang mờ dần |
| BC2 Product fidelity | Cảnh báo, bắt buộc xác nhận | Sai hình dáng, màu hoặc chi tiết so với ảnh gốc | Khác do góc máy, ánh sáng |
| BC3 Brand colors | Cảnh báo, bắt buộc xác nhận | Màu của chữ hoặc mảng đồ họa lệch mã màu trong guidelines | Màu của footage |
| BC4 Typography | Cảnh báo, bắt buộc xác nhận | Chữ chèn không giống font trong brand assets | Chữ có sẵn trong footage |
| BC5 Claim accuracy | **Chặn** | Giá, ngày, số liệu, công dụng khác hoặc không có trong brief và guidelines | Câu cảm xúc, không nêu thông tin kiểm chứng được |
| BC6 Brand asset stability | Cảnh báo, bắt buộc xác nhận | Logo hoặc sản phẩm đổi hình giữa các frame | Đổi do xoay hoặc bị che |
| BC7 Brand pronunciation | Cảnh báo, bắt buộc xác nhận | Bản chép lời ra tên khác tên brand | Không có lời đọc |
| BC8 Tone of voice | Cảnh báo | Người xem thấy trái với tone of voice trong guidelines | Guidelines không nêu |

## Output quality

| Mã | Mức cao nhất | Báo khi | Không báo khi |
|---|---|---|---|
| Q1 Human anatomy | Cảnh báo | Thừa, thiếu, dính ngón; mặt hoặc cơ thể biến dạng | Bị che, hoặc nhòe do chuyển động |
| Q2 Imaging quality | Cảnh báo | Chủ thể chính mờ, nhiễu, cháy sáng | Nền xóa phông |
| Q3 Aesthetic quality | Cảnh báo | Người xem thấy bố cục hoặc ánh sáng chưa đạt | Máy không tự báo |
| Q4 Legibility | Cảnh báo | Tương phản dưới 4,5:1 (chữ lớn 3:1), hoặc hiện dưới 0,33 giây mỗi từ | Chữ trang trí có sẵn trong footage |
| Q5 Temporal consistency | Cảnh báo | Cùng người, vật, bối cảnh mà đổi hình, màu hoặc số lượng | Sang shot khác theo brief |
| Q6 Motion quality | Cảnh báo | Frame lặp hoặc đảo thứ tự; vật xuyên nhau, biến mất | Tua nhanh, slow motion có chủ ý |
| Q7 Dynamic degree | Cảnh báo | Hình đứng từ 2 giây; từ 1 đến 2 giây nếu ở giữa shot | Màn kết có logo hoặc chữ |
| Q8 Scene transitions | Cảnh báo | Khung đen, trắng hoặc lạ chen vào; hiệu ứng đứt giữa chừng; trái với brief | Lướt, quét, mờ dần chạy trọn vẹn, kể cả khi shot cũ còn thấy trong lúc chuyển |
| Q9 Audio clarity | **Chặn** | Brief yêu cầu có tiếng mà video không có tiếng. Im lặng từ 2 giây ở giữa, hoặc âm lượng lệch quá 1 LUFS so với mức brief ghi, thì chỉ cảnh báo | Tiếng nhỏ dần ở cuối |
| Q10 Audio-visual sync | Cảnh báo | Người xem thấy tiếng lệch với hành động hoặc miệng | Video chỉ có nhạc nền |

## Compliance

| Mã | Mức cao nhất | Báo khi | Không báo khi |
|---|---|---|---|
| CP1 Content safety | Cảnh báo, bắt buộc xác nhận | Có hình ảnh bạo lực, nhạy cảm, phản cảm | – |
| CP2 Usage rights | Cảnh báo, bắt buộc xác nhận | Có người thật, nhạc hoặc logo bên thứ ba chưa rõ quyền | Tài sản có trong brand assets |
| CP3 Format specs | **Chặn** | Trái mục **bắt buộc** trong hồ sơ nền tảng. Mục khuyến nghị thì cảnh báo | Mục chưa xác minh |
| CP4 Safe zone | Cảnh báo | Copy chính hoặc logo nằm trong vùng bị giao diện che | Hồ sơ chưa có số đo |
| CP5 Flashing | **Chặn** | Quá 3 lần nhấp nháy trong một giây | Một lần cut |

**Tổng: 7 tiêu chí được phép chặn** (BR3, BR5, BC1, BC5, Q9, CP3, CP5), **22 tiêu chí chỉ cảnh báo**, trong đó 7 tiêu chí bắt buộc xác nhận (BC2, BC3, BC4, BC6, BC7, CP1, CP2).

## Ngưỡng lấy từ đâu

| Ngưỡng | Nguồn |
|---|---|
| Tương phản 4,5:1 và 3:1 | [WCAG 2.2](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html), viết cho web, dùng làm mốc tham khảo |
| 0,33 giây mỗi từ | [BBC Subtitle Guidelines](https://www.bbc.co.uk/accessibility/forproducts/guides/subtitles/), cho phụ đề tiếng Anh |
| 2 giây đứng hình, im lặng | Mặc định của [FFmpeg](https://ffmpeg.org/ffmpeg-filters.html) |
| 3 lần nhấp nháy mỗi giây | [28]; code hiện chỉ đo gần đúng trên toàn frame |
| Lệch 1 LUFS âm lượng, lệch 0,5 giây thời lượng thì cảnh báo, đứng hình 1–2 giây ở giữa shot | **Tự đặt** |
| Cách chia chặn và cảnh báo, nhãn bắt buộc xác nhận, các dòng "Không báo khi" | **Tự đặt**, bàn từ một ca Q8 trên video thật và mức rủi ro với brand |

## Cần kiểm chứng
- **Tỉ lệ cảnh báo đúng:** số cảnh báo người đồng ý ÷ tổng số cảnh báo.
- **Lỗi bị sót:** lỗi người chấm thấy mà bộ chấm không báo.
- **Chặn oan:** video người duyệt mà bộ chấm chặn.
