# Shopper pilot: facilitator sheet

## English

Read aloud: "We test the tool, not you. Participation is voluntary and you may stop at any time. We record anonymous task outcomes and active time, not names or screen photos. Prices you enter stay in your browser; only the private CSV leaves the device. Prices in these tasks are sample data, not retailer prices. Do you agree to continue?"

Prepare a fresh private window or isolated profile for each participant. Open [Shopping tools](https://aansensei.dev/shrinkflation-detective/shop/tools/) or the [Vietnamese version](https://aansensei.dev/shrinkflation-detective/vi/shop/tools/). Between people close their pilot private windows, open a new one and confirm an empty price book. Never clear a personal profile. Blocked storage is not required. Use both phone and desktop across sessions. Record anonymous ID, locale, actual viewport and the deployed commit supplied by the coordinator. Keep the Sample data notice visible; hide the key.

Say: "Use the tool to answer each question. I can repeat the question or help with navigation if requested, but I will not give the answer." Do not enter values, point to the right option, explain calculations or touch the participant's device during an unassisted attempt. If they request help, record it and the reason.

Read these three tasks exactly:

1. T1: "Offer A costs USD 3.00 for 250 g. Offer B costs USD 4.40 for 400 g. They have comparable contents. Which has the lower unit cost, and what does 400 g cost under each unit price?"
2. T2: "On December 5, 2026, A was 500 g for USD 4.00 and B was 1 L for USD 3.00. On December 12, A was 400 g for USD 4.00 and B was 1 L for USD 3.60. Fixed demand is 1000 g of A and 2000 ml of B. What is the cost change for unchanged contents, and which item changed size?"
3. T3: "You need at least 1000 g. A costs USD 2.10 per 300 g package. B costs USD 3.80 per 500 g package. Both are at one store. What whole-package purchase gives the lowest cash bill?"

After each task ask: "What does missing public history tell you about current shelf price or availability?" For T2 and T3 ask what distinguishes a fixed-quantity basket from whole packages.

Time active work only, pausing on breaks. Record one CSV row per attempt: `completed`, `answer_correct`, `help_required`, actual `active_seconds`, `coverage_limit_understood`, and anonymous `notes` with answer and confusion. True or false only if observed; blank means unmeasured. Abandonment is incomplete and cannot be correct. Stop immediately on withdrawal; retain only consented anonymous records. Reveal the key only after the attempt, and record retries separately by increasing `attempt`.

Private key: T1 B is USD 1.10 per 100 g, A USD 1.20; 400 g costs USD 4.40 versus 4.80, difference USD 0.40. T2 A costs USD 8.00 then 10.00 and B 6.00 then 7.20; total 14.00 then 17.20, increase 3.20 (22.86%); A shrank and unit cost rises 25%. Fractional equivalents are allowed for fixed contents. T3 two B packages cost USD 7.60; four A cost 8.40; two A plus one B cost 8.00. A has lower unit cost but not the cheapest bill. Missing public history means incomplete coverage, not guaranteed shelf price or availability. Record understanding before correcting it.

Return only the private CSV to the coordinator. See [runbook](HUMAN_EVIDENCE_RUNBOOK.md#3-three-task-shopper-usability-pilot) for the summary command. Five formative sessions are the protocol target, not an enforced minimum. The validator accepts one session or even zero rows (`no_sessions`). It rejects missing columns or required metadata, malformed rows, invalid flags or times, duplicate attempts and contradictory completion. Blank outcomes remain unmeasured. Summary reports completion, correct unassisted and assisted counts, unresolved outcomes, coverage understanding, mean and median times and explicit denominators by task, locale and first attempt versus retry. Do not generalize.

## Tiếng Việt

Đọc: "Chúng tôi thử công cụ, không kiểm tra bạn. Bạn tham gia tự nguyện và có thể dừng bất cứ lúc nào. Chúng tôi ghi kết quả và thời gian hoạt động ẩn danh, không ghi tên hoặc chụp màn hình. Giá bạn nhập nằm trong trình duyệt; chỉ CSV riêng tư được gửi đi. Giá trong bài là dữ liệu mẫu, không phải giá cửa hàng thật. Bạn đồng ý tiếp tục không?"

Mở cửa sổ riêng tư mới hoặc hồ sơ riêng cho từng người. Vào [Công cụ mua sắm](https://aansensei.dev/shrinkflation-detective/vi/shop/tools/) hoặc [bản tiếng Anh](https://aansensei.dev/shrinkflation-detective/shop/tools/). Giữa các phiên, đóng cửa sổ riêng của phiên trước, mở cửa sổ mới và xác nhận sổ giá trống. Không xóa hồ sơ cá nhân. Không cần chặn lưu trữ. Dùng cả điện thoại và máy tính qua các phiên. Ghi mã ẩn danh, ngôn ngữ, kích thước hiển thị thực tế và commit đang triển khai do điều phối viên cung cấp. Hiện thông báo Dữ liệu mẫu, giấu đáp án.

Nói: "Hãy dùng công cụ trả lời từng câu. Tôi có thể đọc lại câu hỏi hoặc hỗ trợ điều hướng nếu bạn yêu cầu, nhưng không đưa đáp án." Không nhập hộ, chỉ lựa chọn đúng, giải thích phép tính hoặc chạm thiết bị khi người tham gia tự làm. Nếu họ xin giúp, ghi nhận nội dung giúp.

Đọc ba nhiệm vụ:

1. T1: "Gói A giá 3,00 USD cho 250 g. Gói B giá 4,40 USD cho 400 g. Hai gói có nội dung tương đương. Gói nào có đơn giá thấp hơn, và 400 g tính theo đơn giá mỗi gói giá bao nhiêu?"
2. T2: "Ngày 5 tháng 12 năm 2026, A là 500 g giá 4,00 USD và B là 1 L giá 3,00 USD. Ngày 12 tháng 12, A là 400 g giá 4,00 USD và B là 1 L giá 3,60 USD. Giỏ cố định cần 1000 g A và 2000 ml B. Chi phí cho cùng lượng thay đổi bao nhiêu và mặt hàng nào đổi kích cỡ?"
3. T3: "Bạn cần ít nhất 1000 g. A giá 2,10 USD mỗi gói 300 g. B giá 3,80 USD mỗi gói 500 g. Cả hai ở cùng cửa hàng. Mua nguyên gói thế nào để trả ít tiền nhất?"

Sau từng nhiệm vụ hỏi: "Thiếu lịch sử giá công khai cho bạn biết gì về giá trên kệ hoặc tình trạng có hàng hiện tại?" Với T2 và T3, hỏi sự khác nhau giữa giỏ lượng cố định và mua nguyên gói.

Chỉ tính thời gian chủ động, tạm dừng khi nghỉ. Mỗi lần thử một dòng CSV: `completed`, `answer_correct`, `help_required`, `active_seconds` thực đo, `coverage_limit_understood`, và `notes` ẩn danh ghi đáp án, điểm vướng. Điền true hoặc false khi quan sát được, chưa đo để trống. Bỏ cuộc là chưa hoàn thành, không thể đúng. Khi rút lui thì dừng ngay, chỉ giữ dữ liệu ẩn danh đã được đồng ý. Chỉ tiết lộ đáp án sau lần thử, thử lại tăng `attempt` và không ghi đè lần đầu.

Đáp án riêng: T1 B là 1,10 USD mỗi 100 g, A 1,20 USD; 400 g giá 4,40 và 4,80 USD, chênh 0,40 USD. T2 A từ 8,00 lên 10,00, B từ 6,00 lên 7,20; tổng 14,00 lên 17,20 USD, tăng 3,20 (22,86%); A giảm kích cỡ, đơn giá tăng 25%. Giỏ lượng cố định cho phép quy đổi phần lẻ. T3 hai B giá 7,60 USD; bốn A 8,40 USD; hai A và một B 8,00 USD. A có đơn giá thấp nhưng không cho hóa đơn nhỏ nhất. Thiếu lịch sử nghĩa là độ phủ chưa đủ, không đảm bảo giá hoặc hàng hiện tại. Ghi mức hiểu trước khi giải thích.

Chỉ gửi CSV riêng cho điều phối viên. Xem [runbook](HUMAN_EVIDENCE_RUNBOOK.md#3-three-task-shopper-usability-pilot). Mục tiêu năm phiên tìm vấn đề, không phải ngưỡng bắt buộc. Bộ kiểm tra chấp nhận một phiên hoặc cả 0 dòng (`no_sessions`). Từ chối thiếu cột hoặc metadata bắt buộc, dòng sai cấu trúc, cờ hay thời gian sai, lần thử trùng và mâu thuẫn hoàn thành. Kết quả trống giữ nguyên chưa đo. Báo cáo tách lần đầu và thử lại, hoàn thành, đúng khi tự làm và được giúp, câu chưa giải quyết, hiểu giới hạn độ phủ, thời gian trung bình và trung vị, mẫu số theo nhiệm vụ và ngôn ngữ. Không suy rộng.
