/* Che do Chi xem (2.0.11) - gan boi web/chi_xem.py cung window.CS_QUYEN = {m:'xem'|'', t:[[tien_to|regex, 0|1, 'p'|'r'|'e'], ...]}.
   Vo hieu hoa (disabled + mo di + chu thich) moi bieu mau POST / nut ghi ma nguoi dung khong co quyen ghi; MutationObserver cho phan tu sinh dong.
   Danh dau ngoai le: data-cho-phep (khong bao gio khoa); data-ghi (luon coi la thao tac ghi). BACKEND van la chot chinh. */
(function () {
  var Q = window.CS_QUYEN; if (!Q || window.__csChiXem) return; window.__csChiXem = 1;
  var M = Q.m === 'xem', R = [], P = {}, E = {};
  (Q.t || []).forEach(function (x) {
    if (x[2] === 'r') { try { R.push([new RegExp(x[0]), x[1]]); } catch (e) { } } else if (x[2] === 'e') E[x[0]] = x[1]; else P[x[0]] = x[1];
  });
  var THONG_BAO = 'Chỉ xem: bạn không có quyền thay đổi mục này.';
  function khop(p, t) { if (t === '/') return p === '/'; var g = t.replace(/\/+$/, ''); return p === t || p.indexOf(g + '/') === 0 || (t.slice(-1) === '-' && p.indexOf(t) === 0); }
  function ghiDuoc(path) {   /* 1 | 0 | null (khong khai) */
    var p0 = path.replace(/\/+$/, '') || '/';
    if (Object.prototype.hasOwnProperty.call(E, p0)) return E[p0];
    for (var i = 0; i < R.length; i++) if (R[i][0].test(path)) return R[i][1];
    var tot = -1, kq = null;
    for (var t in P) if (Object.prototype.hasOwnProperty.call(P, t) && t.length > tot && khop(path, t)) { tot = t.length; kq = P[t]; }
    return kq;
  }
  function choPhep(path) { var g = ghiDuoc(path); return g === null ? !M : g === 1; }
  function duongDan(u) { try { var x = new URL(u || location.href, location.href); return x.origin === location.origin ? x.pathname : null; } catch (e) { return null; } }

  function khoa(el) {
    if (el.__csx) return; el.__csx = 1;
    el.classList.add('cs-chi-xem'); el.setAttribute('aria-disabled', 'true'); el.setAttribute('data-chi-xem', '1');
    if ('disabled' in el) el.disabled = true; else el.setAttribute('tabindex', '-1');
    if (!el.getAttribute('title')) el.setAttribute('title', 'Chỉ xem');
  }
  function xuLyForm(f) {
    if (f.__csf || f.hasAttribute('data-cho-phep')) return;
    if ((f.getAttribute('method') || 'get').toLowerCase() !== 'post') return;
    var p = duongDan(f.getAttribute('action')); if (p === null || choPhep(p)) return;
    f.__csf = 1; f.classList.add('cs-chi-xem-form');
    f.querySelectorAll('input,select,textarea,button').forEach(function (c) { if (!c.hasAttribute('data-cho-phep') && c.type !== 'hidden') khoa(c); });
    if (!f.querySelector('.cs-chi-xem-ghi')) { var g = document.createElement('div'); g.className = 'cs-chi-xem-ghi'; g.textContent = 'Chỉ xem'; f.insertBefore(g, f.firstChild); }
  }
  var DONG_TU;
  try { DONG_TU = new RegExp('^(xóa|xoá|lưu|thêm|tạo|cài|gỡ|gửi|chạy|áp dụng|cập nhật|đổi|sửa|bật|tắt|khởi động|dừng|thu hồi|cấp|nhập|tải lên|ghi|triển khai|đặt lại|khôi phục|sao lưu|mở khóa|khóa|save|delete|remove|add|create|install|run|apply|update|upload|start|stop|restart)(?![\\p{L}])', 'iu'); } catch (e) { DONG_TU = null; }
  function xuLyNut(b) {
    if (b.__csx || b.hasAttribute('data-cho-phep') || b.closest('[data-cho-phep]')) return;
    if (b.hasAttribute('data-ghi')) { khoa(b); return; }
    var f = b.closest('form');
    if (f) return;                                     /* nut trong bieu mau: do xuLyForm quyet dinh */
    if (!M || b.closest('nav,header,.dock,aside,.chips')) return;
    var oc = b.getAttribute('onclick') || '';
    var txt = (b.textContent || b.value || b.getAttribute('aria-label') || '').trim();
    try { txt = txt.replace(/^[^\p{L}]+/u, ''); } catch (e) { }
    if (/fetch\(|XMLHttpRequest|\.post\(|method\s*:\s*['"]POST/i.test(oc) || (DONG_TU && DONG_TU.test(txt))) khoa(b);
  }
  function quet(goc) {
    if (!goc || goc.nodeType !== 1) return;
    var fs = goc.matches && goc.matches('form') ? [goc] : [];
    fs = fs.concat([].slice.call(goc.querySelectorAll('form'))); fs.forEach(xuLyForm);
    var ns = goc.matches && goc.matches('button,input[type=button],input[type=submit],.btn,[role=button],[data-ghi]') ? [goc] : [];
    ns = ns.concat([].slice.call(goc.querySelectorAll('button,input[type=button],input[type=submit],.btn,[role=button],[data-ghi]')));
    ns.forEach(function (n) { if (n.tagName === 'A' && !n.hasAttribute('data-ghi') && !/^(#|javascript:)?$/.test(n.getAttribute('href') || '')) return; xuLyNut(n); });
  }
  function chay() { quet(document.body); }
  var hang = [], dat = false;
  function lenLich() { if (dat) return; dat = true; (window.requestAnimationFrame || setTimeout)(function () { dat = false; var d = hang; hang = []; d.forEach(quet); }); }
  if (window.MutationObserver) new MutationObserver(function (ms) { ms.forEach(function (m) { [].forEach.call(m.addedNodes, function (n) { if (n.nodeType === 1) hang.push(n); }); }); if (hang.length) lenLich(); }).observe(document.documentElement, { childList: true, subtree: true });

  var cuoi = null;
  document.addEventListener('click', function (e) { var t = e.target; cuoi = t && t.closest ? t.closest('button,[role=button],a,input') : null; }, true);
  ['click', 'submit', 'keydown'].forEach(function (ev) {
    document.addEventListener(ev, function (e) {
      var t = e.target; if (!t || !t.closest) return;
      if (ev === 'keydown' && e.key !== 'Enter' && e.key !== ' ') return;
      if (t.closest('.cs-chi-xem') || (ev === 'submit' && t.classList && t.classList.contains('cs-chi-xem-form'))) { e.preventDefault(); e.stopPropagation(); bao(); }
    }, true);
  });
  var tt;
  function bao() {
    var d = document.getElementById('cs-chi-xem-toast');
    if (!d) { d = document.createElement('div'); d.id = 'cs-chi-xem-toast'; d.setAttribute('role', 'status'); document.body.appendChild(d); }
    d.textContent = THONG_BAO; clearTimeout(tt); tt = setTimeout(function () { if (d.parentNode) d.parentNode.removeChild(d); }, 3500);
  }
  function chan(url, method) {   /* true neu thao tac ghi nay chac chan bi tu choi: khong gui len may chu */
    if (!method || /^(GET|HEAD|OPTIONS)$/i.test(method)) return false;
    var p = duongDan(url); return p !== null && !choPhep(p);
  }
  function hoc() { if (cuoi && !cuoi.__csx && !cuoi.hasAttribute('data-cho-phep')) khoa(cuoi); }   /* nut gan bang JS khong nhan ra duoc: mo di ngay khi bi chan */
  var f0 = window.fetch;
  if (f0) window.fetch = function (u, o) {
    var url = typeof u === 'string' ? u : (u && u.url), method = (o && o.method) || (u && u.method) || 'GET';
    if (chan(url, method)) { bao(); hoc(); return Promise.resolve(new Response(JSON.stringify({ ok: false, loi: THONG_BAO }), { status: 403, headers: { 'Content-Type': 'application/json' } })); }
    return f0.apply(this, arguments);
  };
  var xo = window.XMLHttpRequest && XMLHttpRequest.prototype.open, xs = window.XMLHttpRequest && XMLHttpRequest.prototype.send;
  if (xo) {
    XMLHttpRequest.prototype.open = function (m, u) { this.__csm = m; this.__csu = u; return xo.apply(this, arguments); };
    XMLHttpRequest.prototype.send = function () {
      if (chan(this.__csu, this.__csm)) { var x = this; bao(); hoc(); setTimeout(function () { try { if (x.onerror) x.onerror(new Event('error')); x.dispatchEvent(new Event('error')); } catch (e) { } }, 0); return; }
      return xs.apply(this, arguments);
    };
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', chay); else chay();
})();
