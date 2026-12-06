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

Việc còn lại: chạy lại một lượt "EUR USD news" ở phiên Claude Code có WebSearch để có mẫu có nguồn thật.
