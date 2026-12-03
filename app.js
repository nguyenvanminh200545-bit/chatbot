/* MedChat — xử lý giao diện chat, gọi api/chat.php */
(() => {
  const $ = (s) => document.querySelector(s);
  const thread = $('#thread'), input = $('#input'), form = $('#composer'), sendBtn = $('#send');
  const quick = $('#quick'), welcome = $('#welcome');
  const MAX_TURNS = +document.body.dataset.maxTurns || 8;
  const LN2 = Math.log(2);
  const ECG = '<svg viewBox="0 0 40 24" aria-hidden="true"><path d="M1 13h9l3-8 5 15 4-11 2 4h15"/></svg>';

  let sessionId = null, mode = 'B2', busy = false, finished = false, started = false;

  /* ---------- tiện ích ---------- */
  const esc = (t) => String(t ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const pct = (p) => Math.round(p * 1000) / 10;

  // Markdown tối giản: **đậm**, danh sách "- " / "1. ", đoạn văn
  function md(text) {
    const lines = esc(text).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>').replace(/(^|[^*])\*([^*\n]+)\*(?!\*)/g, '$1<em>$2</em>').split(/\n/);
    let html = '', list = null;
    const close = () => { if (list) { html += `</${list}>`; list = null; } };
    for (const raw of lines) {
      const l = raw.trim();
      let m;
      if ((m = l.match(/^[-•*]\s+(.*)/))) { if (list !== 'ul') { close(); html += '<ul>'; list = 'ul'; } html += `<li>${m[1]}</li>`; }
      else if ((m = l.match(/^\d+[.)]\s+(.*)/))) { if (list !== 'ol') { close(); html += '<ol>'; list = 'ol'; } html += `<li>${m[1]}</li>`; }
      else if (l === '') { close(); }
      else { close(); html += `<p>${l}</p>`; }
    }
    close();
    return html;
  }

  function scrollDown() {
    requestAnimationFrame(() => {
      thread.scrollTop = thread.scrollHeight;
      if (window.matchMedia('(max-width: 920px)').matches) window.scrollTo({ top: document.body.scrollHeight });
    });
  }

  function addMsg(role, html, extra = '') {
    if (welcome) welcome.remove();
    const el = document.createElement('div');
    el.className = `msg ${role} ${extra}`.trim();
    el.innerHTML = (role === 'user' ? '' : `<div class="who">${ECG}</div>`) + `<div class="bubble">${html}</div>`;
    thread.appendChild(el);
    scrollDown();
    return el;
  }

  function setBusy(b) {
    busy = b;
    sendBtn.disabled = b || finished;
    input.disabled = finished;
    form.classList.toggle('locked', finished);
  }

  function lockMode(lock) {
    document.querySelectorAll('.mode button').forEach((b) => (b.disabled = lock && b.dataset.mode !== mode));
  }

  /* ---------- gọi API ---------- */
  async function api(payload) {
    const res = await fetch('api/chat.php', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
    });
    let data;
    try { data = await res.json(); }
    catch { throw new Error(`Máy chủ trả về dữ liệu không hợp lệ (HTTP ${res.status}). Kiểm tra Apache đã chạy và thư mục nằm trong htdocs.`); }
    if (!res.ok || data.error) throw new Error(data.error || `Lỗi HTTP ${res.status}`);
    return data;
  }

  async function send(text) {
    text = text.trim();
    if (!text || busy || finished) return;
    started = true; lockMode(true);
    addMsg('user', esc(text).replace(/\n/g, '<br>'));
    input.value = ''; autosize(); quick.hidden = true;
    setBusy(true);
    const typing = addMsg('bot', '<span class="typing" aria-label="Đang trả lời"><i></i><i></i><i></i></span>');
    try {
      const d = await api({ action: 'message', session_id: sessionId, mode, text });
      sessionId = d.session_id;
      typing.remove();
      renderReply(d);
      renderPanel(d);
    } catch (e) {
      typing.remove();
      addMsg('bot', `<p><strong>Không gửi được.</strong> ${esc(e.message)}</p>`, 'error');
    } finally {
      setBusy(false);
      if (!finished) input.focus();
    }
  }

  /* ---------- hiển thị câu trả lời ---------- */
  function renderReply(d) {
    let html = md(d.reply);
    if (d.finished) {
      finished = true;
      const why = d.stop_reason_text ? ` (${esc(d.stop_reason_text)})` : '';
      html = `<span class="final-tag">Kết quả sàng lọc sau ${d.turn} lượt hỏi${why}</span>` + html;
      addMsg('bot', html, 'final');
      $('#btnNew').classList.add('pulse');
      input.placeholder = 'Phiên đã kết thúc. Bấm "Tư vấn mới" để bắt đầu lại.';
    } else {
      // tô đậm câu hỏi cuối cùng (dòng kết thúc bằng "?")
      html = html.replace(/<p>([^<]*\?)<\/p>(?![\s\S]*<p>)/, '<p class="q">$1</p>');
      addMsg('bot', html);
      quick.hidden = !/\?\s*(<\/p>|<\/li>)?\s*$/.test(html);
    }
  }

  /* ---------- bảng chẩn đoán ---------- */
  function renderPanel(d) {
    const belief = d.belief || [];
    const lead = $('#lead'), ddx = $('#ddx');
    if (belief.length) {
      const top = belief[0];
      const second = belief[1];
      const gap = second ? pct(top.prob - second.prob) : null;
      lead.innerHTML = `
        <p class="lead-name">${esc(top.disease)}</p>
        <div class="lead-prob">${pct(top.prob)}<small>%</small></div>
        <div class="lead-sub">${d.finished ? 'Khả năng cao nhất khi kết thúc' : 'Khả năng cao nhất hiện tại'}${gap !== null ? `, hơn khả năng thứ hai ${gap} điểm %` : ''}</div>`;
      ddx.innerHTML = belief.slice(1).map((b) => `
        <li><div class="row"><b>${esc(b.disease)}</b><span>${pct(b.prob)}%</span></div>
        <div class="bar"><i data-w="${Math.max(pct(b.prob), 1)}"></i></div></li>`).join('');
      ddx.insertAdjacentHTML('afterbegin', `<li><div class="row"><b>${esc(top.disease)}</b><span>${pct(top.prob)}%</span></div><div class="bar"><i data-w="${pct(top.prob)}"></i></div></li>`);
      requestAnimationFrame(() => ddx.querySelectorAll('.bar i').forEach((i) => (i.style.width = i.dataset.w + '%')));
      $('#panelPeek').textContent = `${top.disease} ${Math.round(top.prob * 100)}%`;
    }

    // đồng hồ đo
    $('#meters').hidden = false;
    $('#mTurn').textContent = `${d.turn} / ${d.max_turns || MAX_TURNS}`;
    $('#turnBar').style.width = Math.min(100, (d.turn / (d.max_turns || MAX_TURNS)) * 100) + '%';
    if (d.entropy !== null && d.entropy !== undefined && belief.length) {
      const hmax = Math.log(belief.length) / LN2 || 1;
      const h = d.entropy > hmax * 1.01 ? d.entropy / LN2 : d.entropy; // chấp nhận cả nats lẫn bits
      $('#mEnt').textContent = `${h.toFixed(2)} bit`;
      $('#entBar').style.width = Math.min(100, (h / hmax) * 100) + '%';
    } else {
      $('#mEnt').textContent = mode === 'B1' ? 'không tính' : '–';
      $('#entBar').style.width = '0';
    }

    // câu hỏi ứng viên + IG
    const cands = d.candidates || [];
    const why = $('#whyBlock');
    if (cands.length) {
      why.hidden = false;
      $('#cands').innerHTML = cands.map((c) =>
        `<li class="${c.q === d.chosen ? 'chosen' : ''}"><span>${esc(c.q)}</span><em>IG ${(+c.ig).toFixed(3)}</em></li>`).join('');
    } else if (d.finished || mode === 'B1') {
      why.hidden = mode === 'B1';
    }

    // cờ đỏ
    const flags = d.flags || [];
    $('#flagBanner').hidden = !flags.length;
    $('#flagList').textContent = flags.join(', ');

    // hồ sơ
    renderRecord(d.state || {});
  }

  function renderRecord(st) {
    const rows = [];
    const val = (v) => Array.isArray(v) ? v.filter(Boolean).map((x) => esc(typeof x === 'object' ? JSON.stringify(x) : x)).join(', ') : esc(v);
    if (st.tuoi || st.gioi) rows.push(['Người bệnh', [st.tuoi ? `${esc(st.tuoi)} tuổi` : '', esc(st.gioi || '')].filter(Boolean).join(', ')]);
    if (st.ly_do_kham) rows.push(['Lý do khám', esc(st.ly_do_kham)]);
    if (Array.isArray(st.trieu_chung) && st.trieu_chung.length) {
      rows.push(['Triệu chứng', st.trieu_chung.map((t) => {
        const name = typeof t === 'string' ? t : t.ten;
        const no = typeof t === 'object' && t.co === false;
        const tip = typeof t === 'object' && t.chi_tiet ? ` title="${esc(t.chi_tiet)}"` : '';
        return `<span class="sym${no ? ' no' : ''}"${tip}>${esc(name)}</span>`;
      }).join('')]);
    }
    if (st.tien_su && st.tien_su.length) rows.push(['Tiền sử', val(st.tien_su)]);
    if (st.yeu_to_nguy_co && st.yeu_to_nguy_co.length) rows.push(['Yếu tố nguy cơ', val(st.yeu_to_nguy_co)]);
    const known = ['tuoi', 'gioi', 'ly_do_kham', 'trieu_chung', 'tien_su', 'yeu_to_nguy_co'];
    for (const [k, v] of Object.entries(st)) {
      if (known.includes(k) || v === null || v === '' || (Array.isArray(v) && !v.length)) continue;
      rows.push([k.replace(/_/g, ' '), val(v)]);
    }
    $('#stateBlock').hidden = !rows.length;
    $('#record').innerHTML = rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('');
  }

  /* ---------- reset ---------- */
  function resetAll() {
    sessionId = null; finished = false; started = false;
    location.reload();
  }

  /* ---------- sự kiện ---------- */
  function autosize() { input.style.height = 'auto'; input.style.height = Math.min(input.scrollHeight, 140) + 'px'; }
  input.addEventListener('input', autosize);
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(input.value); }
  });
  form.addEventListener('submit', (e) => { e.preventDefault(); send(input.value); });
  quick.addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) send(b.dataset.say); });
  document.getElementById('chips')?.addEventListener('click', (e) => { const b = e.target.closest('.chip'); if (b) send(b.textContent); });
  $('#btnNew').addEventListener('click', () => {
    if (started && !finished && !confirm('Bắt đầu phiên tư vấn mới? Cuộc trò chuyện hiện tại vẫn được lưu trong Lịch sử.')) return;
    resetAll();
  });
  document.querySelectorAll('.mode button').forEach((b) => b.addEventListener('click', () => {
    if (started) return;
    mode = b.dataset.mode;
    try { localStorage.setItem('medchat_mode', mode); } catch {}
    document.querySelectorAll('.mode button').forEach((x) => x.setAttribute('aria-checked', String(x === b)));
  }));
  const toggle = $('#panelToggle');
  toggle.addEventListener('click', () => {
    if (!window.matchMedia('(max-width: 920px)').matches) return;
    const open = $('#panel').classList.toggle('open');
    toggle.setAttribute('aria-expanded', String(open));
  });

  // nhớ chế độ đã chọn
  try {
    const saved = localStorage.getItem('medchat_mode');
    if (saved === 'B1' || saved === 'B2') document.querySelector(`.mode button[data-mode="${saved}"]`).click();
  } catch {}
  input.focus();
})();
