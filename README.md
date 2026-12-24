# Self-Correcting Creative Pipeline

Vương Trường Giang, Challenge 4, option A.

Pipeline tự tìm lỗi trong video do Vita Dream tạo ra, viết feedback để Dream sửa, sau đó kiểm lại và chỉ nhận đoạn sửa đạt.

**Xem bài nộp:** https://vtgiang213.github.io/AI-Marketing-VuongTruongGiang-2A202603834-Challenge4/

## Code

| Bước | File trong `pipeline/` |
|---|---|
| Detect | `judge.py` (AI judge chấm hai lượt), `final_video.py` (đo bằng code, chia video theo shot) |
| Triage | `triage.py` (tự sửa, hỏi user hoặc chỉ ghi chú) |
| Repair | `fix_request.py` (viết feedback cho video), `repair.py` (sửa keyframe và từng shot) |
| Verify | `graft.py` (chỉ lấy đoạn đã sửa), `compare_edit.py` (so phần không được đổi), `campaign.py` (điều kiện nhận, tối đa 2 lần sửa) |
| Điều phối | `run.py`, `flow.py` |

`evaluator/` và `docs/scoring-rules.md` là bộ 29 tiêu chí của Challenge 3.

## Log của demo Green SM

`examples/green_sm/` có hai feedback đã gửi cho Dream và `log.json`, ghi từng bản video được nhận hay bị loại kèm lý do.

## Chạy thử

```
pip install -r requirements.txt
cd pipeline
python -X utf8 test_final_video.py
python -X utf8 test_campaign.py
```

Các test chạy trên máy, không gọi model nên không tốn phí. Khi chấm video thật thì cần `OPENROUTER_API_KEY`. Model đổi bằng `JUDGE_MODEL` (`helium`, `omni-flash`, `qwen4-max`), input đổi bằng `GUI_VIDEO` (`video`, `frame`, `video+frame`), trần chi phí đặt bằng `MAX_USD`.

Pipeline chưa nối trực tiếp vào Dream. File định dạng lệnh của Dream là tài liệu nội bộ nên không có trong repo, vì vậy phần gọi Dream trong `dream.py` chưa chạy được từ repo này.
