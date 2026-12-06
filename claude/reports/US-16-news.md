# US-16: chạy thử mục "Bối cảnh tin tức" (EURUSD)

Ngày: 2026-12-06. Truy vấn dự định: "EUR USD news", giới hạn 24 giờ.

## Kết quả: WebSearch không có trong phiên này

Công cụ WebSearch không tồn tại trong môi trường của agent thực hiện (lỗi: "No such tool available: WebSearch").
Theo quy tắc của mục, agent **không** thay bằng curl, trình duyệt hay nguồn nào khác, và **không tự viết tin**. Mẫu đúng khuôn:

```
Bối cảnh tin tức (chỉ để tham khảo)
Không có công cụ tìm tin, bỏ phần tin tức.
```

## Khuôn khi có WebSearch (chỉ minh họa cấu trúc, KHÔNG phải tin thật)

```
Bối cảnh tin tức (chỉ để tham khảo)
- <một câu tóm tắt, không có giá> [<tên trang>, <liên kết>, <giờ đăng>]
(tối đa 5 ý; không có tin: "Không tìm thấy tin đáng chú ý trong 24 giờ qua.")
Tin chỉ là bối cảnh, không đổi kết luận, mức giá, lot hay quyết định từ chối.
```


## Chạy thật ở phiên điều phối (có WebSearch), 06/12/2026 (Chủ nhật)

Một lượt WebSearch standard, truy vấn "EUR USD news euro dollar December 2026". Kết quả trả về 20 liên kết; áp quy tắc của mục:
- Đa số bài là tháng 12/2025 hoặc tháng 1/2026 (ngày nằm trong đường dẫn FXStreet) → **bỏ** (không trong 24 giờ).
- Bài gần nhất có ngày rõ là của tradingnews.com, đăng **02/12/2026**, cách hôm nay 4 ngày → **bỏ** (ngoài 24 giờ). Bài này còn nêu số liệu giá và mục tiêu giá → kể cả trong 24 giờ cũng không được trích số.
- Bài StoneX về bảng lương Mỹ không ghi rõ năm → **bỏ** (thiếu giờ đăng).
- Bản tóm tắt của công cụ tìm kiếm chứa một khẳng định tự mâu thuẫn về ECB → minh chứng vì sao chỉ lấy ý có nguồn kiểm được, không lấy tóm tắt.

Câu trả lời đúng khuôn cho hôm nay:

```
Bối cảnh tin tức (chỉ để tham khảo)
Không tìm thấy tin đáng chú ý trong 24 giờ qua.
Tin chỉ là bối cảnh, không đổi kết luận, mức giá, lot hay quyết định từ chối.
```

Nhận xét: quy tắc "đủ tên + liên kết + giờ đăng trong 24 giờ" lọc đúng các bài cũ và bài thiếu ngày. Hôm nay là Chủ nhật nên ít tin mới; ngày thường cần chạy lại để thấy mẫu có ý.
