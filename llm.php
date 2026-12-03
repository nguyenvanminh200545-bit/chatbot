<?php
/* Gọi mô hình ngôn ngữ: Qwen2.5-7B qua API kiểu OpenAI (mặc định), Gemini API, hoặc mock để chạy thử */

class LLMError extends RuntimeException {}

function parse_json_loose(string $text) {
    $t = trim(preg_replace('/^```(?:json)?\s*|\s*```$/u', '', trim($text)));
    $v = json_decode($t, true);
    if (is_array($v)) return $v;
    $s = strpos($t, '{'); $e = strrpos($t, '}');
    if ($s !== false && $e !== false && $e > $s) {
        $cand = substr($t, $s, $e - $s + 1);
        $v = json_decode($cand, true);
        if (is_array($v)) return $v;
        $v = json_decode(preg_replace('/,\s*([}\]])/', '$1', $cand), true);
        if (is_array($v)) return $v;
    }
    return null;
}

/**
 * @param array $messages [['role'=>'system'|'user'|'assistant','content'=>...], ...]
 * @return array JSON object do mô hình trả về
 */
function llm_json(array $messages, float $temperature = 0.3, int $max_tokens = 2048): array {
    $c = cfg();
    $prov = $c['llm_provider'] ?? 'qwen';
    if ($prov === 'mock') return mock_llm($messages);
    if ($prov === 'qwen' || $prov === 'openrouter') return qwen_json($messages, $temperature, $max_tokens);

    $key = $c['gemini_api_key'] ?? '';
    if ($key === '' || str_starts_with($key, 'DAN_API_KEY')) {
        throw new LLMError('Chưa cấu hình Gemini API key. Mở file config.php và dán key vào mục gemini_api_key (hoặc đặt llm_provider = "mock" để chạy thử).');
    }
    $system = []; $contents = [];
    foreach ($messages as $m) {
        if ($m['role'] === 'system') { $system[] = $m['content']; continue; }
        $contents[] = ['role' => $m['role'] === 'assistant' ? 'model' : 'user', 'parts' => [['text' => $m['content']]]];
    }
    $body = ['contents' => $contents, 'generationConfig' => [
        'temperature' => $temperature, 'topP' => 0.9, 'maxOutputTokens' => max($max_tokens, 8192), 'responseMimeType' => 'application/json']];
    if ($system) $body['systemInstruction'] = ['parts' => [['text' => implode("\n\n", $system)]]];
    $url = 'https://generativelanguage.googleapis.com/v1beta/models/' . rawurlencode($c['gemini_model']) . ':generateContent';

    $last = '';
    for ($attempt = 0; $attempt < 3; $attempt++) {
        $ch = curl_init($url);
        $opts = [CURLOPT_POST => true, CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => 90,
                 CURLOPT_HTTPHEADER => ['Content-Type: application/json', 'x-goog-api-key: ' . $key],
                 CURLOPT_POSTFIELDS => json_encode($body, JSON_UNESCAPED_UNICODE)];
        if (empty($c['verify_ssl'])) { $opts[CURLOPT_SSL_VERIFYPEER] = false; $opts[CURLOPT_SSL_VERIFYHOST] = 0; }
        else {
            // XAMPP trên Windows có sẵn bộ chứng chỉ ở đây; dùng nó để tránh lỗi "unable to get local issuer certificate"
            foreach (['C:\\xampp\\apache\\bin\\curl-ca-bundle.crt', 'C:\\xampp\\php\\extras\\ssl\\cacert.pem'] as $ca) {
                if (is_file($ca)) { $opts[CURLOPT_CAINFO] = $ca; break; }
            }
        }
        curl_setopt_array($ch, $opts);
        $raw = curl_exec($ch);
        $err = curl_error($ch);
        $code = curl_getinfo($ch, CURLINFO_HTTP_CODE);
        curl_close($ch);
        if ($raw === false) throw new LLMError('Không kết nối được Gemini: ' . $err);
        if ($code === 429 || $code >= 500) { $last = "HTTP $code"; sleep(2 + 3 * $attempt); continue; }
        $data = json_decode($raw, true);
        if ($code !== 200) {
            $msg = $data['error']['message'] ?? substr($raw, 0, 300);
            $hint = match (true) {
                $code === 400 && stripos($msg, 'API key') !== false => ' → API key sai: kiểm tra lại gemini_api_key trong config.php.',
                $code === 403 => ' → Key không có quyền: tạo key mới tại aistudio.google.com/apikey.',
                $code === 404 => ' → Tên model không tồn tại: đổi gemini_model trong config.php (vd gemini-3.5-flash-lite).',
                default => '',
            };
            throw new LLMError("Gemini trả lỗi HTTP $code: $msg$hint");
        }
        $text = '';
        foreach ($data['candidates'][0]['content']['parts'] ?? [] as $part)
            if (empty($part['thought']) && isset($part['text'])) $text .= $part['text'];
        $obj = parse_json_loose($text);
        if ($obj !== null) return $obj;
        $last = 'JSON không hợp lệ';
    }
    $tip = str_contains($last, '429') ? ' (hết lượt miễn phí theo phút/ngày: chờ một lúc hoặc đổi gemini_model sang gemini-3.5-flash-lite)' : '';
    throw new LLMError('Gọi Gemini thất bại: ' . $last . $tip . '. Hãy thử lại sau ít giây.');
}

/* CA bundle có sẵn trong XAMPP (Windows), tránh lỗi "unable to get local issuer certificate" */
function curl_ssl_opts(array $c): array {
    if (empty($c['verify_ssl'])) return [CURLOPT_SSL_VERIFYPEER => false, CURLOPT_SSL_VERIFYHOST => 0];
    foreach (['C:\\xampp\\apache\\bin\\curl-ca-bundle.crt', 'C:\\xampp\\php\\extras\\ssl\\cacert.pem'] as $ca)
        if (is_file($ca)) return [CURLOPT_CAINFO => $ca];
    return [];
}

/* ---------------- Qwen2.5-7B-Instruct qua API kiểu OpenAI ----------------
 * Dùng được cho: Ollama trên Colab (qua đường hầm cloudflared), NVIDIA build, OpenRouter, Ollama trên máy... */
function qwen_json(array $messages, float $temperature, int $max_tokens): array {
    $c = cfg();
    $base = rtrim(trim($c['qwen_base_url'] ?? ''), '/');
    if ($base === '' || str_contains($base, 'DAN_')) {
        throw new LLMError('Chưa cấu hình địa chỉ máy chủ Qwen. Mở config.php, điền qwen_base_url (vd link trycloudflare.com in ra từ notebook Colab, nhớ thêm /v1 ở cuối).');
    }
    if (!preg_match('~/v1$~', $base)) $base .= '/v1';
    $key = $c['qwen_api_key'] ?? '';
    $model = $c['qwen_model'] ?? 'qwen2.5:7b';
    $msgs = array_map(fn($m) => ['role' => $m['role'], 'content' => $m['content']], $messages);
    $body = ['model' => $model, 'messages' => $msgs, 'temperature' => $temperature, 'top_p' => 0.9,
             'max_tokens' => $max_tokens, 'response_format' => ['type' => 'json_object'], 'stream' => false];
    $last = '';
    for ($attempt = 0; $attempt < 3; $attempt++) {
        $ch = curl_init($base . '/chat/completions');
        $headers = ['Content-Type: application/json', 'HTTP-Referer: http://localhost/medchat', 'X-Title: MedChat'];
        if ($key !== '' && !str_contains($key, 'DAN_')) $headers[] = 'Authorization: Bearer ' . $key;
        curl_setopt_array($ch, [CURLOPT_POST => true, CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT => 180,
            CURLOPT_CONNECTTIMEOUT => 15, CURLOPT_HTTPHEADER => $headers,
            CURLOPT_POSTFIELDS => json_encode($body, JSON_UNESCAPED_UNICODE)] + curl_ssl_opts($c));
        $raw = curl_exec($ch); $err = curl_error($ch); $code = curl_getinfo($ch, CURLINFO_HTTP_CODE);
        curl_close($ch);
        if ($raw === false) throw new LLMError("Không kết nối được máy chủ Qwen ($base): $err. Nếu dùng Colab: kiểm tra notebook còn chạy và link trycloudflare trong config.php còn đúng.");
        $data = json_decode($raw, true);
        $msg = is_array($data) ? ($data['error']['message'] ?? (is_string($data['error'] ?? null) ? $data['error'] : '')) : '';
        if ($code === 401 || $code === 403) throw new LLMError("Máy chủ Qwen từ chối API key (HTTP $code) → kiểm tra qwen_api_key trong config.php.");
        if ($code === 404) throw new LLMError("HTTP 404: $msg → tên model \"$model\" không có trên máy chủ này, hoặc qwen_base_url sai (phải kết thúc bằng /v1).");
        if ($code === 429 || $code >= 500 || $code === 408 || $code === 0) { $last = "HTTP $code $msg"; sleep(2 + 3 * $attempt); continue; }
        if ($code !== 200) throw new LLMError("Máy chủ Qwen trả lỗi HTTP $code: " . ($msg ?: substr((string)$raw, 0, 300)));
        $obj = parse_json_loose((string)($data['choices'][0]['message']['content'] ?? ''));
        if ($obj !== null) return $obj;
        $last = 'JSON không hợp lệ';
    }
    throw new LLMError('Gọi Qwen thất bại: ' . $last . '. Hãy thử lại sau ít giây.');
}

/* ---------------- Chế độ mock: trả lời giả lập để xem giao diện ---------------- */
function mock_llm(array $messages): array {
    $all = mb_strtolower(implode("\n", array_column($messages, 'content')), 'UTF-8');
    $last = end($messages)['content'];
    $pool = [
        'bụng' => ['Viêm ruột thừa', 'Viêm dạ dày ruột', 'Sỏi túi mật', 'Viêm tụy', 'Viêm loét dạ dày tá tràng'],
        'ho'   => ['Viêm phế quản', 'Viêm phổi', 'Cúm', 'Hen phế quản', 'Viêm họng'],
        'họng' => ['Viêm họng', 'Viêm amidan cấp', 'Cúm', 'Viêm thanh quản', 'Viêm xoang'],
    ];
    $ds = ['Viêm họng', 'Cúm', 'Viêm phế quản', 'Trào ngược dạ dày thực quản', 'Viêm dạ dày ruột'];
    foreach ($pool as $kw => $list) if (str_contains($all, $kw)) { $ds = $list; break; }
    $n = substr_count($all, 'câu hỏi vừa hỏi') + substr_count($all, '"role":"assistant"');
    $boost = min(0.12 * mb_substr_count($all, 'có'), 0.45);
    $ps = [0.32 + $boost, 0.24, 0.18, 0.14, 0.12];
    $diff = []; foreach ($ds as $i => $d) $diff[] = ['disease' => $d, 'prob' => $ps[$i]];
    if (str_contains($last, 'Viết lời kết')) {
        return ['text' => "Bạn đang có các triệu chứng đã mô tả ở trên.\n\n- **{$ds[0]}**: phù hợp với triệu chứng chính.\n- **{$ds[1]}**: cần phân biệt thêm.\n\nKhuyến nghị: **nên đi khám sớm** để được bác sĩ kiểm tra. *(Đây là câu trả lời ở chế độ mock.)*"];
    }
    if (str_contains($last, 'quy trình có cấu trúc')) {
        $qs = [
            "Cơn đau/triệu chứng có nặng dần lên trong 24 giờ qua không?",
            "Bạn có sốt trên 38 độ không?",
            "Triệu chứng có xuất hiện sau khi ăn không?",
            "Bạn có buồn nôn hoặc nôn không?",
            "Trước đây bạn đã từng bị như vậy chưa?",
            "Bạn có thấy khó thở khi gắng sức không?",
            "Bạn có đi ngoài phân lỏng không?",
        ];
        $out = [];
        foreach (array_slice($qs, ($n * 2) % 3, 5) as $j => $q) {
            $py = []; foreach ($ds as $i => $_) $py[] = round(0.15 + 0.7 * ((($i + $j) * 37) % 10) / 10, 2);
            $out[] = ['question' => $q, 'type' => $j < 4 ? 'phan_biet' : 'kham_pha', 'p_yes' => $py];
        }
        return ['state' => ['ly_do_kham' => 'mô phỏng', 'trieu_chung' => [['ten' => 'triệu chứng chính', 'co' => true, 'chi_tiet' => '']]],
                'answer_to_last' => str_contains(mb_strtolower($last, 'UTF-8'), 'không') ? 'khong' : 'co',
                'differential' => $diff, 'questions' => $out];
    }
    // B1 naive
    $turns = count(array_filter($messages, fn($m) => $m['role'] === 'assistant'));
    if ($turns >= 3) return ['action' => 'ket_luan', 'question' => '', 'differential' => $diff];
    return ['action' => 'hoi', 'question' => ['Bạn bị triệu chứng này bao lâu rồi?', 'Bạn có sốt không?', 'Có ai trong nhà bị giống bạn không?'][$turns], 'differential' => $diff];
}
