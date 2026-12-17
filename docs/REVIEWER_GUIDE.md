# Blind matching review: reviewer guide

## English

You will compare product pairs without knowing which method selected them. A full prospective pack assigns 12 pairs per arm, 24 total, if readiness gates pass. Use the actual count in your pack. No human duration is measured yet, so no session length in minutes can be promised. Take breaks.

1. Receive only `blind_review_pack.json` from the study coordinator. Open [Blind study](https://aansensei.dev/shrinkflation-detective/macro-health/#blind-review-study) in a fresh private window. On mobile, expand Blind study. Choose the JSON file or paste it and select Load pasted pack JSON. Stop if rejected.
2. Enter your assigned anonymous handle. Inspect the given title, brand, variant, quantity and unit. Choose comparable variant, coexisting package size, different variant, unknown, skip or disagreement. Record a factual rationale of 5 to 1000 characters. Choose Unknown if uncertain. A confirmed successor requires separate verified evidence and is disabled for ordinary browser decisions. Save each decision in order.
3. Do not search for answers, view evaluator manifests or rankings, or discuss items with the operator. Pause during breaks and resume only while inspecting. Hidden tabs and inactivity of 60 seconds automatically pause. Never fabricate time or clear storage during a session.
4. Under Session export, restore, and reset, choose Export completed session JSON only after all pairs are recorded. If stopping early, export incomplete session before closing. Send the untouched JSON privately to the coordinator. Do not publish it.
5. **Independent adjudicator:** browser exports are local operator reviews, not independent adjudications, even for a second person. Obtain the blinded adjudication CSV from the coordinator instead. Work separately and never see the operator decisions. Fill `decision`, `rationale`, anonymous `adjudicator_id`, actual UTC ISO-8601 `recorded_at`, and `active_duration_ms` only if actually measured. Leave immutable metadata unchanged. Use `confirmed_successor` only with a verified evidence case ID and `evidence_confirmed=true`; otherwise use `unknown`. Return the CSV privately. Leave unfinished rows unfinished.

Practice packs only rehearse the process and cannot support prospective inference.

## Tiếng Việt

Bạn sẽ so sánh các cặp sản phẩm mà không biết phương pháp nào chọn chúng. Bộ triển vọng đầy đủ có 12 cặp mỗi nhóm, tổng 24 cặp nếu đạt điều kiện. Dùng số mục thực tế trong bộ. Chưa đo thời lượng người thật nên không thể hứa số phút. Có thể nghỉ khi cần.

1. Chỉ nhận `blind_review_pack.json` từ điều phối viên. Mở [Đánh giá mù](https://aansensei.dev/shrinkflation-detective/vi/macro-health/#blind-review-study) trong cửa sổ riêng tư mới. Trên điện thoại, mở mục đánh giá mù. Chọn tệp JSON hoặc dán nội dung rồi tải bộ. Dừng nếu bị từ chối.
2. Nhập mã ẩn danh được giao. Xem tên, thương hiệu, biến thể, lượng và đơn vị được cung cấp. Chọn biến thể tương đương, kích cỡ cùng tồn tại, biến thể khác, chưa biết, bỏ qua hoặc bất đồng. Ghi lý do thực tế từ 5 đến 1000 ký tự. Thiếu bằng chứng thì chọn Chưa biết. Xác nhận sản phẩm kế nhiệm cần bằng chứng riêng đã xác minh và bị vô hiệu hóa trong quyết định trình duyệt thông thường. Lưu lần lượt theo thứ tự.
3. Không tìm đáp án, xem manifest phân tích hay thứ hạng, hoặc trao đổi các cặp với người vận hành. Tạm dừng lúc nghỉ, chỉ tiếp tục khi đang kiểm tra. Tab ẩn hoặc không hoạt động 60 giây tự tạm dừng. Không bịa thời gian hoặc xóa dữ liệu phiên.
4. Trong mục xuất, khôi phục và đặt lại phiên, chọn xuất JSON hoàn chỉnh chỉ khi đã ghi mọi cặp. Nếu dừng sớm, xuất phiên chưa hoàn tất trước khi đóng. Gửi nguyên JSON riêng cho điều phối viên. Không đăng công khai.
5. **Người phân xử độc lập:** JSON trình duyệt luôn là đánh giá của người vận hành, kể cả người thứ hai. Nhận CSV phân xử mù từ điều phối viên. Làm riêng, không xem quyết định người vận hành. Điền `decision`, `rationale`, mã ẩn danh `adjudicator_id`, `recorded_at` thực tế theo UTC ISO-8601, và `active_duration_ms` chỉ nếu đo được. Không sửa metadata cố định. Chỉ dùng `confirmed_successor` khi có mã bằng chứng đã xác minh và `evidence_confirmed=true`; nếu không chọn `unknown`. Gửi CSV riêng. Giữ nguyên dòng chưa hoàn tất.

Bộ luyện tập chỉ diễn tập, không hỗ trợ suy luận triển vọng.
