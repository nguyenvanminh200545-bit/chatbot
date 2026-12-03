<?php
/* =====================================================================
 *  CẤU HÌNH CHATBOT – chỉ cần sửa file này
 * ===================================================================== */
return [
    // ---- Mô hình ngôn ngữ ------------------------------------------------
    // 'qwen'   : Qwen2.5-7B-Instruct, cùng mô hình với phần thực nghiệm (xem HUONG_DAN.md, mục "Chạy Qwen")
    // 'gemini' : Gemini API (dự phòng)
    // 'mock'   : chạy thử không cần key (câu trả lời giả lập, chỉ để xem giao diện)
    'llm_provider' => 'qwen',

    // Cách A – Qwen chạy trên Colab bằng Ollama (giống hệt thực nghiệm):
    //   qwen_base_url = link https://....trycloudflare.com/v1 do notebook in ra, qwen_model = 'qwen2.5:7b', key để trống
    // Cách B – NVIDIA build (build.nvidia.com):
    //   qwen_base_url = 'https://integrate.api.nvidia.com/v1', qwen_model = 'qwen/qwen2.5-7b-instruct', key = nvapi-...
    'qwen_base_url' => 'DAN_LINK_MAY_CHU_QWEN_VAO_DAY',
    'qwen_model'    => 'qwen2.5:7b',
    'qwen_api_key'  => '',

    'gemini_api_key' => 'DAN_API_KEY_CUA_BAN_VAO_DAY',
    'gemini_model'   => 'gemini-3.8-flash',      // nếu báo hết lượt (429) hoặc lỗi model: đổi sang 'gemini-3.5-flash-lite'
    'verify_ssl'     => true,                    // để true; chỉ đổi false nếu gặp lỗi SSL khi demo trên máy cá nhân

    // ---- Cơ sở dữ liệu MySQL (mặc định của XAMPP) -----------------------
    'db_driver' => 'mysql',
    'db_host'   => '127.0.0.1',
    'db_port'   => 3306,
    'db_name'   => 'medchat',
    'db_user'   => 'root',
    'db_pass'   => '',                           // XAMPP mặc định không có mật khẩu
    'sqlite_path' => __DIR__ . '/medchat.sqlite',// chỉ dùng khi db_driver = 'sqlite'

    // ---- Tham số hội thoại: giống hệt phần thực nghiệm (MedClarify) -----
    'k'           => 5,      // số bệnh trong chẩn đoán phân biệt
    'n_questions' => 5,      // số câu hỏi ứng viên mỗi lượt
    'max_turns'   => 10,     // số câu hỏi tối đa
    'p_stop'      => 0.97,   // dừng khi xác suất bệnh đứng đầu ≥ ngưỡng này
    'gap_stop'    => 0.85,   // hoặc khi top1 - top2 ≥ ngưỡng này
    'min_ig'      => 0.01,   // hoặc khi câu hỏi tốt nhất có IG < ngưỡng này (bit)
    'alpha'       => 0.5,    // trọng số hậu nghiệm Bayes khi trộn với phân phối mới của LLM
    'temp_T'      => 1.1,    // temperature scaling làm mượt xác suất
    'temperature' => 0.3,
];
