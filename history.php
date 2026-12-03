<?php
require_once __DIR__ . '/lib/db.php';

function h($s) { return htmlspecialchars((string)$s, ENT_QUOTES, 'UTF-8'); }
function md_lite(string $t): string {
    $t = preg_replace('/\*\*(.+?)\*\*/u', '<strong>$1</strong>', h($t));
    $t = preg_replace('/(^|[^*])\*([^*\n]+)\*(?!\*)/u', '$1<em>$2</em>', $t);
    $out = ''; $list = false;
    foreach (preg_split('/\n/', $t) as $line) {
        $l = trim($line);
        if (preg_match('/^[-•*]\s+(.*)/u', $l, $m) || preg_match('/^\d+[.)]\s+(.*)/u', $l, $m)) {
            if (!$list) { $out .= '<ul>'; $list = true; }
            $out .= '<li>' . $m[1] . '</li>';
        } else {
            if ($list) { $out .= '</ul>'; $list = false; }
            if ($l !== '') $out .= '<p>' . $l . '</p>';
        }
    }
    return $out . ($list ? '</ul>' : '');
}

$error = null; $sessions = []; $msgs = []; $cur = null;
$sid = $_GET['id'] ?? null;
try {
    $sessions = db()->query(
        "SELECT s.id, s.mode, s.status, s.turn, s.created_at,
                (SELECT content FROM messages m WHERE m.session_id = s.id AND m.role = 'user' ORDER BY m.id LIMIT 1) AS first_msg
         FROM sessions s ORDER BY s.created_at DESC LIMIT 100")->fetchAll();
    $sessions = array_values(array_filter($sessions, fn($r) => $r['first_msg'] !== null));
    if (!$sid && $sessions) $sid = $sessions[0]['id'];
    if ($sid) {
        $st = db()->prepare('SELECT role, content, created_at FROM messages WHERE session_id = ? ORDER BY id');
        $st->execute([$sid]);
        $msgs = $st->fetchAll();
        foreach ($sessions as $s) if ($s['id'] === $sid) $cur = $s;
    }
} catch (Throwable $e) {
    $error = $e->getMessage();
}
$ecg = '<svg viewBox="0 0 40 24" aria-hidden="true"><path d="M1 13h9l3-8 5 15 4-11 2 4h15"/></svg>';
?><!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Lịch sử tư vấn – MedChat</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="assets/style.css?v=3">
</head>
<body>
<header class="topbar">
  <a class="brand" href="index.php">
    <svg class="brand-mark" viewBox="0 0 40 24" aria-hidden="true"><path d="M1 13h9l3-8 5 15 4-11 2 4h15"/></svg>
    <span class="brand-name">MedChat</span>
    <span class="brand-scope">hô hấp và tiêu hoá</span>
  </a>
  <div class="top-actions"><a class="btn-new" href="index.php" style="text-decoration:none">Tư vấn mới</a></div>
</header>

<div class="page">
  <h1>Lịch sử tư vấn</h1>
  <p class="sub">Các phiên được lưu trong cơ sở dữ liệu MySQL <code>medchat</code>.</p>

  <?php if ($error): ?>
    <div class="setup-warn" role="alert">Không đọc được cơ sở dữ liệu: <?= h($error) ?>. Kiểm tra MySQL đã Start trong XAMPP và đã import <code>database.sql</code>.</div>
  <?php elseif (!$sessions): ?>
    <p class="empty">Chưa có phiên tư vấn nào. <a href="index.php">Bắt đầu tư vấn</a> để thấy lịch sử ở đây.</p>
  <?php else: ?>
  <div class="hist">
    <ul class="sess-list">
      <?php foreach ($sessions as $s): ?>
      <li><a href="?id=<?= h($s['id']) ?>" class="<?= $s['id'] === $sid ? 'active' : '' ?>">
        <span class="t"><?= h($s['first_msg']) ?></span>
        <span class="m"><?= h(date('H:i d/m/Y', strtotime($s['created_at']))) ?>, <?= (int)$s['turn'] ?> lượt
          <span class="tag"><?= $s['mode'] === 'B1' ? 'Hỏi tự do' : 'Hỏi thông minh' ?></span>
          <span class="tag <?= $s['status'] === 'finished' ? 'done' : '' ?>"><?= $s['status'] === 'finished' ? 'Đã kết luận' : 'Dang dở' ?></span>
        </span>
      </a></li>
      <?php endforeach; ?>
    </ul>
    <div class="transcript">
      <?php foreach ($msgs as $m): ?>
        <div class="msg <?= $m['role'] === 'user' ? 'user' : 'bot' ?>">
          <?php if ($m['role'] !== 'user'): ?><div class="who"><?= $ecg ?></div><?php endif; ?>
          <div class="bubble"><?= $m['role'] === 'user' ? nl2br(h($m['content'])) : md_lite($m['content']) ?></div>
        </div>
      <?php endforeach; ?>
    </div>
  </div>
  <?php endif; ?>
</div>
</body>
</html>
