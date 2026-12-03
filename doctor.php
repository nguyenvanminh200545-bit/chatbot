<?php
/* "Bác sĩ" chatbot: B2 (DST + chọn câu hỏi theo IG + Bayes) và B1 (LLM tự hỏi) */
require_once __DIR__ . '/db.php';
require_once __DIR__ . '/llm.php';
require_once __DIR__ . '/infogain.php';
require_once __DIR__ . '/redflags.php';
require_once __DIR__ . '/prompts.php';

const EMERGENCY_MSG = '⚠️ **Cảnh báo:** bạn mô tả dấu hiệu cần được khám **cấp cứu ngay** (%s). Hãy gọi **115** hoặc đến cơ sở y tế gần nhất, không tự điều trị tại nhà.';

function dist_from(array $items, int $k): array {
    $out = [];
    foreach (array_slice($items, 0, $k) as $it) {
        if (!is_array($it)) continue;
        $name = trim((string)($it['disease'] ?? ''));
        if ($name === '') continue;
        $out[$name] = ($out[$name] ?? 0) + max((float)($it['prob'] ?? 0), 0);
    }
    return $out ? normalize_dist($out) : [];
}

function finish_summary(array &$s): string {
    $c = cfg();
    $out = llm_json([['role' => 'user', 'content' => prompt_summary(
        jenc((object)$s['state']), jenc(array_map(fn($p) => round($p, 2), ranked($s['belief']))), $s['flags'])]],
        $c['temperature'], 800);
    $txt = trim((string)($out['text'] ?? ''));
    if ($txt === '') {
        $top = array_slice(ranked($s['belief']), 0, 3, true);
        $txt = 'Các khả năng có thể gặp: ' . implode(', ', array_map(fn($d, $p) => "$d (" . round($p * 100) . '%)', array_keys($top), $top))
             . '. Đây chỉ là gợi ý tham khảo, bạn nên đi khám để được bác sĩ chẩn đoán.';
    }
    if ($s['flags']) $txt = sprintf(EMERGENCY_MSG, implode(', ', $s['flags'])) . "\n\n" . $txt;
    return $txt;
}

/** Xử lý một tin nhắn; trả về dữ liệu cho giao diện */
function process_message(array &$s, string $text): array {
    $c = cfg();
    $new_flags = red_flags($text);
    foreach ($new_flags as $f) if (!in_array($f, $s['flags'], true)) $s['flags'][] = $f;
    $meta = ['flags' => $new_flags, 'candidates' => [], 'ig' => null, 'entropy' => null];

    if ($s['mode'] === 'B1') {
        $s['history'][] = ['role' => 'user', 'content' => $text];
        $force = $s['turn'] >= $c['max_turns'];
        $msgs = array_merge([['role' => 'system', 'content' => prompt_naive_system()]], $s['history'],
            $force ? [['role' => 'user', 'content' => 'Bạn đã hết số lượt hỏi. Hãy kết luận ngay với action="ket_luan".']] : []);
        $out = llm_json($msgs, $c['temperature'], 800);
        $d = dist_from($out['differential'] ?? [], $c['k']);
        if ($d) $s['belief'] = $d;
        $q = trim((string)($out['question'] ?? ''));
        $s['history'][] = ['role' => 'assistant', 'content' => jenc($out)];
        if ($force || str_starts_with((string)($out['action'] ?? ''), 'ket') || $q === '') {
            $s['status'] = 'finished'; $s['stop_reason'] = $force ? 'max_turns' : 'model_decided';
            $reply = finish_summary($s);
        } else {
            $s['turn']++; $reply = $q;
            if ($new_flags) $reply = sprintf(EMERGENCY_MSG, implode(', ', $new_flags)) . "\n\nĐể tôi hỏi thêm: " . $reply;
        }
        $meta['entropy'] = $s['belief'] ? entropy($s['belief']) : null;
        return [$reply, $meta];
    }

    // ---------------- B2: DST + IG + Bayes ----------------
    $belief_txt = $s['belief'] ? jenc(array_map(fn($p) => round($p, 3), ranked($s['belief']))) : 'chưa có';
    $prompt = prompt_ig_turn($c['k'], $c['n_questions'], $s['state'] ? jenc((object)$s['state']) : '{} (chưa có)', $belief_txt,
        $s['asked'] ? jenc($s['asked']) : 'chưa có', $s['last_q']['question'] ?? 'không có (đây là tin nhắn đầu tiên)', str_replace('"', "'", $text));
    $out = llm_json([['role' => 'user', 'content' => $prompt]], $c['temperature'], 2048);

    if (!empty($out['state']) && is_array($out['state'])) $s['state'] = $out['state'];
    $ans = in_array($out['answer_to_last'] ?? null, ['co', 'khong', 'khong_ro'], true) ? $out['answer_to_last'] : 'khong_ro';
    // (1) Bayes cho câu hỏi trước
    $post = ($s['last_q'] && $s['belief']) ? bayes_update($s['belief'], $s['last_q']['p_yes'], $ans) : $s['belief'];
    // (2) trộn với phân phối LLM mới + làm mượt
    $llm_d = dist_from($out['differential'] ?? [], $c['k']);
    if ($llm_d) $s['belief'] = temperature_scale(merge_beliefs($post, $llm_d, $c['alpha']), $c['temp_T']);
    elseif ($post) $s['belief'] = $post;
    $order = $llm_d ? array_keys($llm_d) : array_keys(ranked($s['belief']));

    // (3) chấm IG cho các câu hỏi ứng viên
    $cands = [];
    foreach (($out['questions'] ?? []) as $q) {
        if (!is_array($q)) continue;
        $qt = trim((string)($q['question'] ?? ''));
        if ($qt === '' || in_array($qt, $s['asked'], true)) continue;
        $pv = $q['p_yes'] ?? [];
        $p_yes = [];
        foreach (array_keys($s['belief']) as $i => $d) {
            $idx = array_search($d, $order, true);
            $p_yes[$d] = is_array($pv) && $idx !== false && isset($pv[$idx]) ? (float)$pv[$idx] : (is_array($pv) && isset($pv[$d]) ? (float)$pv[$d] : 0.5);
        }
        $cands[] = ['question' => $qt, 'type' => $q['type'] ?? '', 'p_yes' => $p_yes, 'ig' => info_gain($s['belief'], $p_yes)];
    }
    usort($cands, fn($a, $b) => $b['ig'] <=> $a['ig']);
    $best = $cands[0] ?? null;
    [$stop, $reason] = should_stop($s['belief'], $s['turn'], $c, $best ? $best['ig'] : 0.0);
    if (!$best && !$stop) { $stop = true; $reason = 'no_question'; }

    $meta['entropy'] = $s['belief'] ? entropy($s['belief']) : null;
    $meta['candidates'] = array_map(fn($x) => ['q' => $x['question'], 'ig' => round($x['ig'], 3)], $cands);

    if ($stop) {
        $s['status'] = 'finished'; $s['stop_reason'] = $reason; $s['last_q'] = null;
        $reply = finish_summary($s);
    } else {
        $s['turn']++;
        $s['asked'][] = $best['question'];
        $s['last_q'] = ['question' => $best['question'], 'p_yes' => $best['p_yes']];
        $meta['ig'] = round($best['ig'], 3);
        $meta['chosen'] = $best['question'];
        $reply = $best['question'];
        if ($new_flags) $reply = sprintf(EMERGENCY_MSG, implode(', ', $new_flags)) . "\n\nĐể tôi hỏi thêm: " . $reply;
    }
    return [$reply, $meta];
}
