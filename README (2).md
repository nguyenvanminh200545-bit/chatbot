# medchat: Chatbot sàng lọc bệnh qua hội thoại đa lượt (Experiments P2)

Hệ thống chatbot tiếng Việt hỏi bệnh từng bước, gợi ý các bệnh hô hấp và tiêu hóa có khả năng. Code thực nghiệm được thiết kế theo **MedClarify** (Wong et al., arXiv 2602.17308, 2026).

## Cấu trúc

```
medchat_project/
├── Experiments_P2.ipynb     # notebook Colab: chạy thực nghiệm + mở app (bắt đầu từ đây)
├── run_experiments.py       # chạy thực nghiệm bằng dòng lệnh
├── app.py                   # app chat Gradio
├── data/test_cases.json     # 50 hồ sơ ca test (25 bệnh × 2 ca), chuẩn hóa từ Meddies Consultant
└── medchat/
    ├── llm.py               # client cho mọi API tương thích OpenAI (Ollama, Gemini...), cache + retry
    ├── prompts.py           # toàn bộ prompt tiếng Việt
    ├── infogain.py          # entropy, độ lợi thông tin, cập nhật Bayes, điều kiện dừng
    ├── doctor.py            # B0/Upper (một lần), B1 (naïve), B2 (DST + IG)
    ├── agents.py            # bệnh nhân mô phỏng, bộ chấm điểm, lớp cờ đỏ
    ├── runner.py            # chạy thực nghiệm song song, có checkpoint
    ├── metrics.py           # chỉ số, kiểm định McNemar, biểu đồ
    ├── session.py           # phiên chat cho app
    └── mock_llm.py          # LLM giả để kiểm thử offline (không dùng cho số liệu)
```

## Ánh xạ sang phương pháp (5 module)

| Module trong báo cáo | Code |
|---|---|
| 1. NLU / trích xuất triệu chứng | bước (1) trong prompt `IG_TURN` → `state.trieu_chung` |
| 2. Dialogue State Tracker | `IGDoctor.state` (hồ sơ JSON cập nhật mỗi lượt) |
| 3. Chiến lược hỏi & dừng | `infogain.py` + `IGDoctor.step()` |
| 4. Suy luận chẩn đoán (RAG) | **để sang P3** |
| 5. Lớp an toàn (cờ đỏ) | `agents.RED_FLAGS`, bật trong app (`DoctorParams(safety=True)`) |

## Thiết lập thực nghiệm (theo MedClarify)

- 4 agent: PATIENT (LLM đóng vai bệnh nhân) – DOCTOR (chatbot) – UPDATE (DST) – EVALUATOR (LLM chấm, chấp nhận tên đồng nghĩa).
- Ca bị che: bệnh nhân mở đầu chỉ với tuổi, giới và lý do khám chính; các thông tin khác chỉ nói khi được hỏi.
- Mỗi lượt: top-5 chẩn đoán kèm xác suất, 5 câu hỏi ứng viên (4 phân biệt + 1 khám phá), chọn câu có IG lớn nhất.
- Dừng khi: hỏi đủ 10 câu, hoặc P(top-1) ≥ 0,97, hoặc top-1 − top-2 ≥ 0,85, hoặc IG < 0,01.
- temperature 0,3, top-p 0,9. Hậu nghiệm Bayes trộn với phân phối LLM mới (α = 0,5), làm mượt T = 1,1.
- Chỉ số: Top-1/3/5, MRR, số câu hỏi TB, tỉ lệ thu thập thông tin (số fact bệnh nhân đã tiết lộ / tổng fact), entropy theo lượt, McNemar cho cặp cấu hình.

## Chạy nhanh

Colab: upload `medchat_project.zip` vào `MyDrive/medchat/`, mở `Experiments_P2.ipynb`, chạy lần lượt.

Dòng lệnh:
```bash
pip install requests pandas matplotlib gradio
python run_experiments.py --backend mock --n_cases 5 --out results_mock     # kiểm thử, không cần mạng
python run_experiments.py --backend ollama --model qwen2.5:7b --workers 4      # thực nghiệm thật
python app.py --backend ollama --model qwen2.5:7b --share                      # app chat
```

## Lưu ý trung thực khi báo cáo

- Meddies Consultant là dữ liệu **tổng hợp bằng AI**, nhãn `target_disease` có nhiễu: khi duyệt thủ công, một số hội thoại không khớp nhãn (vd nhãn "Viêm xoang" nhưng nội dung về ho ra máu). 50 ca test đã được lọc thủ công để giữ ca khớp nhãn, bỏ ca bệnh nhân tự nói tên bệnh.
- Bệnh nhân mô phỏng và bộ chấm là LLM; nếu dùng cùng mô hình với chatbot thì có thể thiên lệch.
- 50 ca, 1 seed là quy mô pilot: khoảng tin cậy rộng, cần nêu rõ.
