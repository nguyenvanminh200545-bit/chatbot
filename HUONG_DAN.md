# MedChat trên XAMPP – Hướng dẫn chạy

Chatbot sàng lọc bệnh hô hấp và tiêu hoá: PHP + MySQL (XAMPP), mô hình ngôn ngữ **Qwen2.5-7B-Instruct** (cùng mô hình với phần thực nghiệm), chạy bằng Ollama trên GPU Colab (giống phần thực nghiệm) vì laptop không có GPU.
Thuật toán chọn câu hỏi (Information Gain + cập nhật Bayes, theo MedClarify 2026) chạy ngay trong PHP.

## Bước 1. Cài và bật XAMPP
1. Tải XAMPP cho Windows (bản PHP 8.x) tại apachefriends.org, cài vào `C:\xampp`.
2. Mở **XAMPP Control Panel**, bấm **Start** ở **Apache** và **MySQL** (hai dòng chuyển màu xanh).
3. Mở trình duyệt vào `http://localhost`: thấy trang chào XAMPP là được.

## Bước 2. Chép thư mục code
Chép cả thư mục `medchat` vào `C:\xampp\htdocs\`, để có đường dẫn:
```
C:\xampp\htdocs\medchat\index.php
```

## Bước 3. Tạo cơ sở dữ liệu
1. Vào `http://localhost/phpmyadmin`.
2. Chọn tab **Import**, bấm **Choose File**, chọn `C:\xampp\htdocs\medchat\database.sql`, bấm **Import** (hoặc **Go**).
3. Cột bên trái xuất hiện database **medchat** gồm 2 bảng `sessions` và `messages`.

## Bước 4. Bật máy chủ Qwen2.5-7B trên Colab
Laptop không có GPU nên mô hình chạy trên Colab, chatbot XAMPP gọi tới qua một đường link.

1. Vào `colab.research.google.com`, chọn **File → Upload notebook**, chọn file `Qwen_Server_Colab.ipynb` (trong thư mục medchat).
2. **Runtime → Change runtime type → T4 GPU → Save**.
3. **Runtime → Run all**. Đợi 3–5 phút (tải mô hình ~4.7 GB).
4. Ô thứ 4 in ra một dòng dạng:
   ```
   'qwen_base_url' => 'https://abc-xyz.trycloudflare.com/v1',
   ```
5. Mở `C:\xampp\htdocs\medchat\config.php`, thay dòng `'qwen_base_url' => 'DAN_LINK_MAY_CHU_QWEN_VAO_DAY',` bằng dòng vừa copy, lưu file.

Lưu ý:
- Để tab Colab mở suốt lúc demo. Colab miễn phí tự tắt nếu để không quá lâu (khoảng 90 phút không thao tác) hoặc sau vài giờ.
- **Mỗi lần chạy lại notebook, link đổi** → dán link mới vào config.php.
- Hôm báo cáo: bật notebook trước khoảng 10 phút, gửi thử 1 câu để chắc chắn chạy.

### Phương án dự phòng: NVIDIA build (không cần Colab)
NVIDIA cũng có Qwen2.5-7B-Instruct qua API. Đăng nhập `build.nvidia.com`, mở trang mô hình `qwen2_5-7b-instruct`, bấm **Get API Key** (key dạng `nvapi-...`). Trong config.php đặt:
```
'qwen_base_url' => 'https://integrate.api.nvidia.com/v1',
'qwen_model'    => 'qwen/qwen2.5-7b-instruct',
'qwen_api_key'  => 'nvapi-...',
```
(Chưa chắc NVIDIA còn cho dùng miễn phí lâu dài; thử trước khi báo cáo.)

## Bước 5. Chạy
Mở `http://localhost/medchat`. Gõ triệu chứng hoặc bấm một câu mẫu.

- **Hỏi thông minh** (B2): chọn câu hỏi theo Information Gain, xác suất cập nhật bằng Bayes.
- **Hỏi tự do** (B1): mô hình tự hỏi, dùng để so sánh với B2 khi demo.
- Bảng bên phải: 5 khả năng bệnh, lượt hỏi, độ bất định (entropy), "Vì sao hỏi câu này?" (IG của các câu ứng viên), hồ sơ đã ghi nhận.
- **Lịch sử**: xem lại mọi phiên đã lưu trong MySQL.

Lần sau chỉ cần: mở XAMPP, Start Apache + MySQL, vào `http://localhost/medchat`.

## Xem giao diện khi chưa có key
Trong `config.php` đổi `'llm_provider' => 'gemini'` thành `'mock'`: chatbot trả lời bằng dữ liệu giả, đủ để xem và chụp giao diện.

## Lỗi thường gặp
| Hiện tượng | Cách sửa |
|---|---|
| Thanh đỏ "Chưa cấu hình mô hình" | Làm lại Bước 4, nhớ lưu file. |
| "Không kết nối được máy chủ Qwen" | Notebook Colab đã tắt hoặc link đổi: chạy lại notebook, dán link mới. |
| "HTTP 404 … tên model" | Kiểm tra `qwen_model` (Colab: `qwen2.5:7b`) và link có `/v1` ở cuối. |
| Trả lời chậm (>30 giây) | Bình thường ở câu đầu (mô hình đang nạp); nếu luôn chậm, kiểm tra Colab có đang dùng T4 GPU. |
| "Lỗi cơ sở dữ liệu… Unknown database 'medchat'" | Chưa import `database.sql` (Bước 3), hoặc MySQL chưa Start. |
| Apache không Start (cổng 80 bận) | Tắt Skype/IIS; hoặc Config → `httpd.conf` đổi `Listen 80` thành `Listen 8080`, rồi vào `http://localhost:8080/medchat`. |
| MySQL không Start (cổng 3306 bận) | Tắt MySQL khác đang chạy; hoặc đổi cổng trong `my.ini` và sửa `db_port` trong `config.php`. |
| "SSL certificate problem" | Trong `config.php` đặt `'verify_ssl' => false` (chỉ dùng trên máy cá nhân). |
| MySQL có mật khẩu root | Điền vào `db_pass` trong `config.php`. |

## Cấu trúc thư mục
```
medchat/
├─ index.php          giao diện chat
├─ history.php        lịch sử phiên
├─ config.php         API key, model, tham số thuật toán
├─ database.sql       tạo database medchat
├─ api/chat.php       API JSON cho giao diện
├─ lib/               infogain.php (IG, Bayes, entropy), doctor.php (luồng B1/B2),
│                     prompts.php, llm.php (Qwen/Gemini), redflags.php (dấu hiệu cấp cứu), db.php
├─ assets/            style.css, app.js
└─ Qwen_Server_Colab.ipynb   chạy Qwen2.5-7B trên Colab cho chatbot gọi tới
```

## Ghi chú cho báo cáo
Demo và thực nghiệm dùng **cùng mô hình qwen2.5:7b trên Ollama, cùng thuật toán và cùng tham số** (top-5, 5 câu ứng viên, tối đa 10 lượt, dừng khi p ≥ 0.97 hoặc chênh lệch ≥ 0.85). Giao diện web chạy trên XAMPP, mô hình chạy trên GPU T4 của Colab, hai bên nối với nhau qua API kiểu OpenAI.

## Dùng Gemini thay thế (tuỳ chọn)
Đặt `'llm_provider' => 'gemini'` và điền `gemini_api_key`. Lưu ý: một số dự án Google báo lỗi 403 "free tier is not available", khi đó phải bật billing trong AI Studio.
