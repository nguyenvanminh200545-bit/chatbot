<?php
/* Kết nối cơ sở dữ liệu (MySQL của XAMPP, hoặc SQLite để chạy thử) */

function cfg(): array {
    static $c = null;
    if ($c === null) $c = require __DIR__ . '/../config.php';
    return $c;
}

function db(): PDO {
    static $pdo = null;
    if ($pdo) return $pdo;
    $c = cfg();
    if (($c['db_driver'] ?? 'mysql') === 'sqlite') {
        $pdo = new PDO('sqlite:' . $c['sqlite_path']);
        $pdo->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);
        $pdo->exec("CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, mode TEXT DEFAULT 'B2', status TEXT DEFAULT 'active',
            turn INTEGER DEFAULT 0, stop_reason TEXT, state_json TEXT, belief_json TEXT, asked_json TEXT, last_q_json TEXT,
            flags_json TEXT, history_json TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP)");
        $pdo->exec("CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, role TEXT,
            content TEXT, meta_json TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP)");
    } else {
        $dsn = sprintf('mysql:host=%s;port=%d;dbname=%s;charset=utf8mb4', $c['db_host'], $c['db_port'], $c['db_name']);
        $pdo = new PDO($dsn, $c['db_user'], $c['db_pass'], [PDO::ATTR_ERRMODE => PDO::ERRMODE_EXCEPTION]);
    }
    $pdo->setAttribute(PDO::ATTR_DEFAULT_FETCH_MODE, PDO::FETCH_ASSOC);
    return $pdo;
}

function uuid4(): string {
    $d = random_bytes(16);
    $d[6] = chr((ord($d[6]) & 0x0f) | 0x40);
    $d[8] = chr((ord($d[8]) & 0x3f) | 0x80);
    return vsprintf('%s%s-%s-%s-%s-%s%s%s', str_split(bin2hex($d), 4));
}

function jenc($v): string { return json_encode($v, JSON_UNESCAPED_UNICODE); }
function jdec(?string $s, $default = []) { if ($s === null || $s === '') return $default; $v = json_decode($s, true); return $v ?? $default; }

function session_load(string $id): ?array {
    $st = db()->prepare('SELECT * FROM sessions WHERE id = ?');
    $st->execute([$id]);
    $r = $st->fetch();
    if (!$r) return null;
    foreach (['state', 'belief', 'asked', 'last_q', 'flags', 'history'] as $k) {
        $r[$k] = jdec($r[$k . '_json'], $k === 'last_q' ? null : []);
    }
    return $r;
}

function session_create(string $mode): string {
    $id = uuid4();
    db()->prepare("INSERT INTO sessions (id, mode, status, turn, state_json, belief_json, asked_json, flags_json, history_json)
                   VALUES (?, ?, 'active', 0, '{}', '{}', '[]', '[]', '[]')")->execute([$id, $mode === 'B1' ? 'B1' : 'B2']);
    return $id;
}

function session_save(array $s): void {
    db()->prepare('UPDATE sessions SET status=?, turn=?, stop_reason=?, state_json=?, belief_json=?, asked_json=?, last_q_json=?,
                   flags_json=?, history_json=?, updated_at=CURRENT_TIMESTAMP WHERE id=?')
        ->execute([$s['status'], $s['turn'], $s['stop_reason'], jenc((object)$s['state']), jenc((object)$s['belief']),
                   jenc($s['asked']), $s['last_q'] === null ? null : jenc($s['last_q']), jenc($s['flags']), jenc($s['history']), $s['id']]);
}

function message_add(string $sid, string $role, string $content, $meta = null): void {
    db()->prepare('INSERT INTO messages (session_id, role, content, meta_json) VALUES (?, ?, ?, ?)')
        ->execute([$sid, $role, $content, $meta === null ? null : jenc($meta)]);
}
