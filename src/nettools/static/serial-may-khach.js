/* Console System - (c) 2026 zTieuYeuz. Trang "Console may khach": Web Serial + xterm.js. Khong CDN. Chi chu THIET BI TRA VE duoc gui len Console (nhat ky);
   phim nguoi go chi di vao day console, khong gui len server. */
(function () {
  'use strict';
  var root = document.getElementById('smk'); if (!root) return;
  var $ = function (id) { return document.getElementById(id); };
  var csrf = root.dataset.csrf, TOI_DA_LUU = 5 * 1024 * 1024, TOI_DA_CHO = 1024 * 1024, GUI_MS = 2000;
  var term, fit, port, reader, writer, sid = null, seq = 0, doc = false, doan = '', sk = [], cho = [], luuMay = '', dangGui = false, timer = null, daDong = false;
  var dec = new TextDecoder('utf-8'), enc = new TextEncoder();

  function loi(m) { var e = $('smk-loi'); e.textContent = m || ''; e.style.display = m ? '' : 'none'; }
  function tt(m) { $('smk-tt').textContent = m; }
  function nut(noi) { $('smk-noi').disabled = noi; ['smk-ngat', 'smk-break'].forEach(function (i) { $(i).disabled = !noi; }); $('smk-luu').disabled = !luuMay && !noi; }

  if (!('serial' in navigator)) {
    var https = location.protocol === 'https:';
    loi(https ? 'Trình duyệt này không hỗ trợ Web Serial. Hãy dùng Chrome hoặc Edge bản mới.'
              : 'Trang đang mở bằng http nên trình duyệt tắt Web Serial. Mở bằng https://' + location.host + '/serial-may-khach (cài chứng chỉ ở trang Cài chứng chỉ nếu bị cảnh báo).');
    $('smk-noi').disabled = true; return;
  }
  term = new Terminal({ cursorBlink: true, convertEol: false, scrollback: 5000 }); fit = new FitAddon.FitAddon(); term.loadAddon(fit);
  term.open($('smk-term')); fit.fit(); window.addEventListener('resize', function () { fit.fit(); });
  term.onData(function (d) { if (writer) writer.write(enc.encode(d)).catch(function () {}); });   // phim -> day console, KHONG len server
  if (root.dataset.hetHan === '1') $('smk-auth').style.display = '';

  function post(url, body) {
    return fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf }, body: JSON.stringify(body || {}) })
      .then(function (r) { return r.json().then(function (j) { j.http = r.status; return j; }); });
  }
  function can(j) {                       // tra true neu da xu ly loi xac thuc
    if (j && j.can === 'het-han') { $('smk-auth').style.display = ''; return true; }
    if (j && j.can) { loi(j.loi); return true; }
    return false;
  }
  $('smk-auth-gui').onclick = function () {
    post('/serial-may-khach/xac-thuc', { ma: $('smk-ma').value.trim() }).then(function (j) {
      if (j.ok) { $('smk-auth').style.display = 'none'; $('smk-ma').value = ''; loi(''); if (writer && !sid) moPhien(); else gui(); } else loi(j.loi || 'Không xác nhận được.');
    });
  };

  // ---- nhat ky len server: gom ~2 giay/lan, danh so seq (server phat hien thieu doan), xep hang khi mat mang / het han xac thuc
  function xepDoan() {
    if (!doan && !sk.length) return;
    var ev = sk; sk = [];
    do { cho.push({ seq: ++seq, d: doan.slice(0, 16000), ev: ev }); doan = doan.slice(16000); ev = []; } while (doan.length);   // <=16000 ky tu ~ <=48 KB UTF-8 < gioi han 64 KB cua server
    var tong = 0; for (var i = cho.length - 1; i >= 0; i--) { tong += cho[i].d.length; if (tong > TOI_DA_CHO) { cho.splice(0, i + 1); break; } }   // qua day: bo doan cu nhat, server ghi "mat doan"
  }
  function gui() {
    xepDoan();
    if (dangGui || !cho.length || !sid) return Promise.resolve();
    dangGui = true;
    var d = cho[0];
    return post('/serial-may-khach/phien/' + sid + '/ghi', d).then(function (j) {
      dangGui = false;
      if (j.ok) { cho.shift(); if (j.dung) tt('Đã đạt hạn mức nhật ký trên Console: phiên vẫn chạy nhưng không ghi thêm.'); return gui(); }
      if (can(j)) return;
      if (j.http === 404) { sid = null; return moPhien(); }               // dich vu khoi dong lai: mo phien nhat ky moi, doan cho se gui tiep
      cho.shift(); loi('Một đoạn nhật ký bị Console từ chối: ' + (j.loi || j.http));
    }, function () { dangGui = false; });                                 // mat mang: giu doan, thu lai o nhip sau
  }
  function moPhien() {
    var i = port.getInfo ? port.getInfo() : {};
    return post('/serial-may-khach/phien/mo', { baud: +$('smk-baud').value, vid: i.usbVendorId != null ? i.usbVendorId.toString(16).padStart(4, '0') : '', pid: i.usbProductId != null ? i.usbProductId.toString(16).padStart(4, '0') : '' })
      .then(function (j) {
        if (j.ok) { sid = j.sid; seq = 0; cho.forEach(function (d) { d.seq = ++seq; }); if (j.canh_bao) tt(j.canh_bao); return gui(); }   // doan dang cho danh so lai cho phien moi
        if (can(j)) return; loi(j.loi || 'Không mở được nhật ký trên Console.');
      });
  }
  function chiVid() {
    var i = port && port.getInfo ? port.getInfo() : {}; if (i.usbVendorId == null) return;
    var v = i.usbVendorId.toString(16).padStart(4, '0');
    document.querySelectorAll('#smk tr[data-vid]').forEach(function (tr) { tr.style.background = tr.dataset.vid === v ? '#2d3a1f' : ''; });
  }

  // ---- ket noi
  function vongDoc() {
    reader = port.readable.getReader();
    (function lap() {
      reader.read().then(function (r) {
        if (r.done) return;
        term.write(r.value);
        var t = dec.decode(r.value, { stream: true }); doan += t;
        if (luuMay.length < TOI_DA_LUU) luuMay += t;
        if (doan.length > 16000) { xepDoan(); gui(); }
        lap();
      }).catch(function (e) { if (!daDong) { sk.push('loi:' + String(e && e.name || 'doc').slice(0, 40)); ngat('Cổng bị ngắt (rút dây?).'); } });
    })();
  }
  function mo(baud) {
    return port.open({ baudRate: baud }).then(function () { writer = port.writable.getWriter(); vongDoc(); });
  }
  $('smk-noi').onclick = function () {
    loi(''); daDong = false;
    navigator.serial.requestPort().then(function (p) {
      port = p; var b = +$('smk-baud').value;
      return mo(b).then(function () {
        luuMay = ''; doan = ''; sk = ['open', 'baud:' + b]; cho = []; nut(true); tt('Đã kết nối ' + b + ' baud'); chiVid(); term.focus();
        timer = setInterval(gui, GUI_MS); return moPhien();
      });
    }).catch(function (e) { if (e && e.name !== 'NotFoundError') loi('Không mở được cổng: ' + (e.message || e.name) + (e.name === 'NetworkError' ? ' (cổng đang bị chương trình khác dùng, hoặc thiếu quyền: Linux cần nhóm dialout).' : '')); });
  };
  function dongCong() {
    daDong = true;
    var p1 = reader ? reader.cancel().catch(function () {}) : Promise.resolve();
    return p1.then(function () { if (reader) { try { reader.releaseLock(); } catch (e) {} } if (writer) { try { writer.releaseLock(); } catch (e) {} } reader = writer = null; return port ? port.close().catch(function () {}) : null; });
  }
  function guiHet(n) {                    // cho yeu cau dang bay xong roi xa not (toi da ~3 giay)
    return new Promise(function (r) { (function lap(i) { xepDoan(); if ((!cho.length && !dangGui) || i > 60) return r(); (dangGui ? Promise.resolve() : gui()).then(function () { setTimeout(function () { lap(i + 1); }, 50); }); })(0); });
  }
  function ngat(m) {
    if (timer) { clearInterval(timer); timer = null; }
    sk.push('close'); var s = sid;
    return dongCong().then(guiHet).then(function () { return s ? post('/serial-may-khach/phien/' + s + '/dong').catch(function () {}) : null; }).then(function () { sid = null; nut(false); tt(m || 'Đã ngắt'); });
  }
  $('smk-ngat').onclick = function () { ngat(); };
  $('smk-break').onclick = function () {
    if (!port) return; sk.push('break');
    port.setSignals({ break: true }).then(function () { return new Promise(function (r) { setTimeout(r, 300); }); }).then(function () { return port.setSignals({ break: false }); })
      .catch(function (e) { loi('Không gửi được BREAK: ' + (e.message || e.name)); });
  };
  $('smk-baud').onchange = function () {                           // doi baud khi dang noi: dong roi mo lai cung cong
    if (!port || !writer) return; var b = +this.value; sk.push('baud:' + b);
    dongCong().then(function () { daDong = false; return mo(b); }).then(function () { tt('Đã đổi sang ' + b + ' baud'); gui(); }).catch(function (e) { ngat('Không đổi được baud: ' + (e.message || e.name)); });
  };
  navigator.serial.addEventListener('disconnect', function (e) { if (e.target === port) { sk.push('rut-day'); ngat('Dây console đã bị rút.'); } });
  $('smk-luu').onclick = function () {
    var a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([luuMay], { type: 'text/plain;charset=utf-8' }));
    a.download = 'console-' + new Date().toISOString().replace(/[:.]/g, '-') + '.log'; a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
  };
  window.addEventListener('pagehide', function () {              // dong tab: gui not phan con lai (keepalive; sk co 'close'); phien tren server tu het han sau 10 phut khong hoat dong
    if (!sid) return; xepDoan(); sk.push('close');
    xepDoan(); if (!cho.length) return;
    var g = { seq: cho[0].seq, d: cho.map(function (x) { return x.d; }).join(''), ev: [].concat.apply([], cho.map(function (x) { return x.ev; })) };      // MOT yeu cau (nhieu yeu cau song song co the sai thu tu)
    fetch('/serial-may-khach/phien/' + sid + '/ghi', { method: 'POST', keepalive: true, credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf }, body: JSON.stringify(g) });
  });
})();
