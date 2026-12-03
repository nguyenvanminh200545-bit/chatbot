# MedChat – Chatbot hỗ trợ sàng lọc bệnh qua đa lượt hội thoại với mô hình ngôn ngữ lớn

Tiểu luận học phần **Tương tác người – máy (Phần 2: Human–AI Interaction)**
Sinh viên: **Nguyễn Văn Minh** (MSSV 4651050158) – GVHD: **TS. Lê Quang Hùng**
Trường Đại học Quy Nhơn – Khoa Công nghệ thông tin

Chatbot tiếng Việt hỏi bệnh **từng câu một** để sàng lọc 25 bệnh thường gặp thuộc hệ hô hấp và tiêu hóa.
Câu hỏi tiếp theo được chọn theo **độ lợi thông tin** (information gain), xác suất các bệnh được cập nhật bằng **Bayes**,
theo phương pháp của bài báo MedClarify (Wong et al., arXiv:2602.17308, 2026). Một lớp **cờ đỏ** cảnh báo cấp cứu chạy trước mô hình.

> Hệ thống chỉ hỗ trợ sàng lọc ban đầu, **không thay thế bác sĩ**, không kê đơn thuốc.

## Kết quả thực nghiệm (50 ca × 4 cấu hình, Qwen2.5-7B-Instruct, GPU T4)

| Cấu hình | Top-1 | Top-3 | Top-5 | MRR | Số câu hỏi TB | Thu thập thông tin |
|---|---|---|---|---|---|---|
| B0 – Một lần, thiếu thông tin | 36% | 58% | 66% | 0,47 | 0 | 0% |
| B1 – Đa lượt, LLM tự hỏi | 36% | 52% | 60% | 0,45 | 3,7 | 26% |
| **B2 – Đa lượt + IG + Bayes (đề xuất)** | **48%** | 56% | 64% | **0,53** | 5,7 | 34% |
| Upper – Một lần, đủ thông tin | 46% | 72% | 76% | 0,59 | 0 | 100% |

McNemar B1 vs B2: p = 0,11 (chưa có ý nghĩa thống kê với 50 ca). Chi tiết và phân tích: `results/` và báo cáo trong `docs/`.

## Cấu trúc

```
experiments/   Mã nguồn thực nghiệm (Python): medchat/, data/test_cases.json (50 ca), run_experiments.py, Experiments_P2.ipynb
results/       Kết quả thật: compact.json (200 lượt), results.json (bảng chỉ số), biểu đồ, notebook Colab kèm output
webapp/        Hệ thống demo chạy trên XAMPP (PHP + MySQL), gọi Qwen2.5-7B qua API kiểu OpenAI
design/        Ảnh các màn hình giao diện (bản thiết kế Figma: xem link trong design/README.md)
docs/          Báo cáo tiểu luận và slide
```

## Chạy lại thực nghiệm

1. Mở `experiments/Experiments_P2.ipynb` trên Google Colab, chọn **Runtime → Change runtime type → T4 GPU**.
2. Chạy toàn bộ (Ollama + `qwen2.5:7b`, khoảng 1 giờ cho 200 lượt).
3. Kết quả ghi vào `records.jsonl`; `medchat/metrics.py` tính Top-k, MRR, McNemar và vẽ biểu đồ.

## Chạy hệ thống demo

Xem `webapp/HUONG_DAN.md`. Tóm tắt:
1. Cài XAMPP, Start **Apache** và **MySQL**; chép thư mục `webapp` vào `C:\xampp\htdocs\medchat`.
2. Import `database.sql` trong phpMyAdmin.
3. Chạy `webapp/Qwen_Server_Colab.ipynb` trên Colab (GPU T4), copy link `https://…trycloudflare.com/v1` vào `qwen_base_url` trong `config.php`.
4. Mở `http://localhost/medchat`.

## Dữ liệu

- Bộ 50 ca kiểm thử được chuẩn hóa thủ công từ **Meddies Consultant** (Hugging Face, 2026) – xem điều khoản của bộ dữ liệu gốc.
- **ViMQ** (Huy et al., ICONIP 2021) dùng để tham khảo cách diễn đạt triệu chứng.
- Không kèm file dữ liệu gốc (Meddies ~259 MB); tải từ nguồn chính thức.

## Giấy phép

Mã nguồn: MIT. Dữ liệu dẫn xuất tuân theo giấy phép của bộ dữ liệu gốc.
