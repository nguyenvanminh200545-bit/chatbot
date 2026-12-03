<?php
/* API: POST {action: "start"|"message", session_id, mode, text} → JSON */
header('Content-Type: application/json; charset=utf-8');
@set_time_limit(300);
require_once __DIR__ . '/../lib/doctor.php';

function out($arr, int $code = 200) { http_response_code($code); echo json_encode($arr, JSON_UNESCAPED_UNICODE); exit; }

$reason_vn = ['max_turns' => 'đã hỏi đủ số câu tối đa', 'confident' => 'đã đủ tự tin', 'gap' => 'một bệnh vượt trội rõ rệt',
              'no_info_gain' => 'không còn câu hỏi giúp phân biệt thêm', 'no_question' => 'không còn câu hỏi phù hợp',
              'model_decided' => 'mô hình tự kết luận'];
try {
    $in = json_decode(file_get_contents('php://input'), true) ?: [];
    $action = $in['action'] ?? 'message';
    if ($action === 'start') {
        $id = session_create($in['mode'] ?? 'B2');
        out(['session_id' => $id]);
    }
    $sid = (string)($in['session_id'] ?? '');
    $text = trim((string)($in['text'] ?? ''));
    if ($text === '') out(['error' => 'Tin nhắn trống'], 400);
    if (mb_strlen($text) > 1500) $text = mb_substr($text, 0, 1500);
    $s = $sid ? session_load($sid) : null;
    if (!$s) { $sid = session_create($in['mode'] ?? 'B2'); $s = session_load($sid); }
    if ($s['status'] === 'finished') out(['error' => 'Phiên tư vấn đã kết thúc. Bấm "Tư vấn mới" để bắt đầu lại.'], 409);

    message_add($sid, 'user', $text);
    [$reply, $meta] = process_message($s, $text);
    session_save($s);
    $belief = array_map(fn($p) => round($p, 4), ranked($s['belief']));
    $meta['belief'] = $belief;
    message_add($sid, 'bot', $reply, $meta);
    out([
        'session_id' => $sid, 'reply' => $reply, 'finished' => $s['status'] === 'finished',
        'stop_reason' => $s['stop_reason'], 'stop_reason_text' => $reason_vn[$s['stop_reason'] ?? ''] ?? null,
        'turn' => (int)$s['turn'], 'max_turns' => cfg()['max_turns'], 'mode' => $s['mode'],
        'belief' => array_map(fn($d, $p) => ['disease' => $d, 'prob' => $p], array_keys($belief), $belief),
        'candidates' => $meta['candidates'], 'chosen' => $meta['chosen'] ?? null, 'ig' => $meta['ig'],
        'entropy' => $meta['entropy'] !== null ? round($meta['entropy'], 3) : null,
        'flags' => $s['flags'], 'new_flags' => $meta['flags'], 'state' => (object)$s['state'],
    ]);
} catch (LLMError $e) {
    out(['error' => $e->getMessage()], 502);
} catch (PDOException $e) {
    out(['error' => 'Lỗi cơ sở dữ liệu: ' . $e->getMessage() . ' — kiểm tra MySQL đã Start và đã import database.sql chưa.'], 500);
} catch (Throwable $e) {
    out(['error' => 'Lỗi máy chủ: ' . $e->getMessage()], 500);
}
