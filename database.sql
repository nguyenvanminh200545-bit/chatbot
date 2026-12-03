-- Tạo cơ sở dữ liệu cho chatbot sàng lọc bệnh
-- Cách dùng: mở http://localhost/phpmyadmin → tab "Import" → chọn file này → "Import"
CREATE DATABASE IF NOT EXISTS medchat CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE medchat;

CREATE TABLE IF NOT EXISTS sessions (
    id           VARCHAR(36)  NOT NULL PRIMARY KEY,
    mode         VARCHAR(4)   NOT NULL DEFAULT 'B2',
    status       VARCHAR(16)  NOT NULL DEFAULT 'active',   -- active | finished
    turn         INT          NOT NULL DEFAULT 0,          -- số câu đã hỏi
    stop_reason  VARCHAR(32)  NULL,
    state_json   MEDIUMTEXT   NULL,   -- hồ sơ bệnh án (dialogue state)
    belief_json  MEDIUMTEXT   NULL,   -- phân phối xác suất các bệnh
    asked_json   MEDIUMTEXT   NULL,   -- các câu đã hỏi
    last_q_json  MEDIUMTEXT   NULL,   -- câu hỏi vừa hỏi + p_yes
    flags_json   MEDIUMTEXT   NULL,   -- cờ đỏ đã phát hiện
    history_json MEDIUMTEXT   NULL,   -- lịch sử cho chế độ B1
    created_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at   DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS messages (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    session_id  VARCHAR(36)  NOT NULL,
    role        VARCHAR(16)  NOT NULL,      -- user | bot
    content     MEDIUMTEXT   NOT NULL,
    meta_json   MEDIUMTEXT   NULL,          -- xác suất, IG, cờ đỏ tại lượt đó
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_session (session_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
