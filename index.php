<?php
require_once __DIR__ . '/lib/db.php';
$c = cfg();
$provider = $c['llm_provider'] ?? 'qwen';
$key_name = $provider === 'gemini' ? 'gemini_api_key' : 'qwen_base_url';
$key_missing = $provider !== 'mock' && (empty($c[$key_name]) || str_starts_with($c[$key_name], 'DAN_'));
?><!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MedChat – Sàng lọc bệnh hô hấp và tiêu hoá</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="assets/style.css?v=3">
</head>
<body data-max-turns="<?= (int)$c['max_turns'] ?>">

<header class="topbar">
  <a class="brand" href="index.php" aria-label="MedChat, trang chính">
    <svg class="brand-mark" viewBox="0 0 40 24" aria-hidden="true"><path d="M1 13h9l3-8 5 15 4-11 2 4h15"/></svg>
    <span class="brand-name">MedChat</span>
    <span class="brand-scope">hô hấp và tiêu hoá</span>
  </a>
  <div class="top-actions">
    <div class="mode" role="radiogroup" aria-label="Cách bác sĩ AI đặt câu hỏi">
      <button type="button" role="radio" aria-checked="true" data-mode="B2" title="Chọn câu hỏi theo lượng thông tin (Information Gain) và cập nhật xác suất bằng Bayes">Hỏi thông minh</button>
      <button type="button" role="radio" aria-checked="false" data-mode="B1" title="Mô hình tự hỏi tự do, không tính Information Gain">Hỏi tự do</button>
    </div>
    <a class="link-btn" href="history.php">Lịch sử</a>
    <button type="button" class="btn-new" id="btnNew">Tư vấn mới</button>
  </div>
</header>

<?php if ($key_missing): ?>
<div class="setup-warn" role="alert">
  Chưa cấu hình mô hình. Mở <code>config.php</code>, điền dòng <code><?= $key_name ?></code>, lưu file rồi tải lại trang.
</div>
<?php elseif ($provider === 'mock'): ?>
<div class="setup-note">Đang chạy chế độ thử (mock): câu trả lời là dữ liệu giả để kiểm tra giao diện.</div>
<?php endif; ?>

<main class="layout">
  <section class="chat" aria-label="Cuộc trò chuyện">
    <div class="flag-banner" id="flagBanner" hidden role="alert">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3 2 21h20L12 3zm0 6v5m0 3v.5"/></svg>
      <div><strong>Dấu hiệu cần khám cấp cứu:</strong> <span id="flagList"></span>. Gọi <a href="tel:115">115</a> hoặc đến cơ sở y tế gần nhất.</div>
    </div>

    <div class="thread" id="thread" aria-live="polite">
      <div class="welcome" id="welcome">
        <h1>Bạn đang thấy khó chịu ở đâu?</h1>
        <p>Kể triệu chứng bằng lời của bạn. MedChat sẽ hỏi thêm từng câu ngắn, rồi đưa ra các khả năng bệnh và lời khuyên nên đi khám ở đâu.</p>
        <div class="chips" id="chips">
          <button type="button" class="chip">Tôi bị ho có đờm vàng 5 ngày nay, sốt nhẹ về chiều</button>
          <button type="button" class="chip">Hay ợ chua, nóng rát sau xương ức sau khi ăn no</button>
          <button type="button" class="chip">Đau bụng quanh rốn rồi lan xuống hố chậu phải từ sáng</button>
          <button type="button" class="chip">Hắt hơi, sổ mũi trong, ngứa mũi mỗi sáng sớm</button>
        </div>
      </div>
    </div>

    <form class="composer" id="composer" autocomplete="off">
      <label for="input" class="sr-only">Mô tả triệu chứng hoặc trả lời câu hỏi</label>
      <textarea id="input" rows="1" maxlength="1500" placeholder="Mô tả triệu chứng, hoặc trả lời câu hỏi của bác sĩ AI…"></textarea>
      <div class="quick" id="quick" hidden>
        <button type="button" data-say="Có">Có</button>
        <button type="button" data-say="Không">Không</button>
        <button type="button" data-say="Tôi không rõ">Không rõ</button>
      </div>
      <button type="submit" class="send" id="send" aria-label="Gửi">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12h14M13 6l6 6-6 6"/></svg>
      </button>
    </form>
    <p class="disclaimer">MedChat chỉ hỗ trợ sàng lọc ban đầu, không thay thế chẩn đoán của bác sĩ.</p>
  </section>

  <aside class="panel" id="panel" aria-label="Chẩn đoán phân biệt">
    <button type="button" class="panel-toggle" id="panelToggle" aria-expanded="false" aria-controls="panelBody">
      <span>Chẩn đoán phân biệt</span><span class="panel-peek" id="panelPeek">chưa có</span>
    </button>
    <div class="panel-body" id="panelBody">
      <div class="lead" id="lead">
        <p class="lead-empty">Các khả năng bệnh sẽ hiện ở đây sau tin nhắn đầu tiên.</p>
      </div>
      <ol class="ddx" id="ddx"></ol>

      <div class="meters" id="meters" hidden>
        <div class="meter">
          <span class="m-label">Lượt hỏi</span>
          <span class="m-val" id="mTurn">0 / <?= (int)$c['max_turns'] ?></span>
          <div class="track"><i id="turnBar"></i></div>
        </div>
        <div class="meter">
          <span class="m-label" title="Entropy Shannon của phân phối xác suất. Càng thấp, mô hình càng chắc chắn.">Độ bất định</span>
          <span class="m-val" id="mEnt">–</span>
          <div class="track"><i id="entBar"></i></div>
        </div>
      </div>

      <details class="block" id="whyBlock" hidden>
        <summary>Vì sao hỏi câu này?</summary>
        <p class="block-note">Mỗi lượt, mô hình đề xuất vài câu hỏi; MedChat chọn câu có lượng thông tin (IG) cao nhất.</p>
        <ul class="cands" id="cands"></ul>
      </details>

      <details class="block" id="stateBlock" hidden>
        <summary>Hồ sơ đã ghi nhận</summary>
        <dl class="record" id="record"></dl>
      </details>
    </div>
  </aside>
</main>

<script src="assets/app.js?v=3"></script>
</body>
</html>
