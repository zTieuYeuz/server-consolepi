/* Chỉ xem (2.0.11, giao diện): cơ chế DÙNG CHUNG cho mọi trang. Không cần sửa từng trang: backend chỉ gắn thuộc tính lên vùng chứa.
   Hợp đồng thuộc tính (chốt với backend qua chủ dự án):
     data-muc="xem"    trên một vùng (body, main, thẻ, panel tab): mọi nút/biểu mẫu/ô sửa trong vùng bị KHÓA (mờ, không kích hoạt được).
     data-muc="toan"   không làm gì (hoặc vùng con trong vùng "xem" để mở khóa riêng, vd một tab có Toàn quyền).
     data-muc="khong"  vùng bị vô hiệu (inert, mờ) kèm lời giải thích; máy chủ vẫn phải trả 403 cho đường dẫn tương ứng.
   Vùng gần nhất (closest [data-muc]) quyết định.  Ngoại lệ trong vùng "xem":
     data-doc          trên nút/ô/vùng: thao tác CHỈ ĐỌC, giữ nguyên (tìm kiếm, lọc, mở rộng, xem chi tiết, sao chép...).
     data-ghi          trên phần tử khác (a, div role=button, form): ép KHÓA dù không thuộc danh sách mặc định.
   Mặc định bị khóa trong vùng "xem": button, input (trừ hidden/search), select, textarea, [role=button|radio|checkbox|switch], [data-ghi];
   KHÔNG khóa: [data-doc], [aria-expanded], .dep-tab, summary, a (liên kết điều hướng), input[type=search].
   Truy cập: khóa bằng aria-disabled="true" + mô tả "Chỉ xem" (aria-describedby) và GIỮ trong thứ tự Tab (đọc màn hình đọc được lý do);
   ô chữ thêm readonly; bấm/Enter/Space/đổi giá trị/gửi biểu mẫu bị chặn ở pha capture và đọc "Chỉ xem: ..." qua vùng aria-live.
   MutationObserver: nút sinh động (thêm sau khi tải) tự được khóa; đổi data-muc lúc chạy tự khóa/mở khóa.
   LƯU Ý AN NINH: đây chỉ là lớp tiện lợi; chặn thật nằm ở máy chủ (form.submit() trong mã trang vẫn gửi được, máy chủ trả 403). */
(function () {
  'use strict';
  if (window.CSChiXem) return;
  var CHU = 'Chỉ xem: bạn không có quyền thực hiện thao tác này.';
  var CHON = 'button, input:not([type=hidden]):not([type=search]), select, textarea, [role=button], [role=radio], [role=checkbox], [role=switch], [data-ghi]';
  var AN_TOAN = '[data-doc], [data-cho-phep], [aria-expanded], .dep-tab, summary';   /* data-cho-phep = tên backend (web/chi_xem.py) cho cùng ý nghĩa với data-doc */
  var CHU_THICH_ID = 'cx-chu-thich', LIVE_ID = 'cx-live';
  var DEM = 0;

  function phamVi(e) { var v = e.closest ? e.closest('[data-muc]') : null; return v ? v.getAttribute('data-muc') : null; }
  function canKhoa(e) {
    if (e.nodeType !== 1 || !e.matches(CHON)) return false;
    if (e.matches(AN_TOAN) || e.closest('[data-doc], [data-cho-phep]')) return false;
    if (e.disabled) return false;                                      /* đã vô hiệu sẵn */
    return phamVi(e) === 'xem';
  }
  function nenTang() {
    if (document.getElementById(CHU_THICH_ID)) return;
    var s = document.createElement('span'); s.id = CHU_THICH_ID; s.className = 'cx-chu-thich'; s.textContent = CHU; document.body.appendChild(s);
    var l = document.createElement('div'); l.id = LIVE_ID; l.className = 'cx-chu-thich'; l.setAttribute('aria-live', 'polite'); l.setAttribute('role', 'status'); document.body.appendChild(l);
  }
  function khoa(e) {   /* cũng dùng để NÂNG CẤP phần tử mà lớp quyết định của backend (web/chi_xem.py) đã khóa bằng disabled */
    if (e.hasAttribute('data-cx')) return;
    nenTang();
    e.setAttribute('data-cx', '1'); e.setAttribute('data-chi-xem', '1'); e.setAttribute('aria-disabled', 'true'); e.classList.add('cx-khoa');
    if (e.disabled) { e.disabled = false; e.setAttribute('data-cx-dis', '1'); }          /* disabled gốc làm mất Tab/đọc màn hình: đổi sang aria-disabled, việc chặn do pha capture bên dưới */
    var mo = e.getAttribute('aria-describedby') || ''; e.setAttribute('data-cx-mo', mo);
    e.setAttribute('aria-describedby', (mo + ' ' + CHU_THICH_ID).trim());
    var tt = e.getAttribute('title'); e.setAttribute('data-cx-tt', tt == null ? '\u0000' : tt); if (!tt || tt === 'Chỉ xem') e.setAttribute('title', 'Chỉ xem'); else e.setAttribute('title', tt + ' - Chỉ xem');
    if ((e.tagName === 'INPUT' && /^(text|password|email|url|tel|number|date|time|datetime-local|month|week|search)$/i.test(e.type || 'text')) || e.tagName === 'TEXTAREA') { e.setAttribute('data-cx-ro', e.readOnly ? '1' : '0'); e.readOnly = true; }
    if (e.tabIndex < 0 && !e.hasAttribute('tabindex')) { e.setAttribute('tabindex', '0'); e.setAttribute('data-cx-ti', '1'); }   /* role=button thiếu tabindex: vẫn Tab tới được */
    else if (e.getAttribute('tabindex') === '-1') { e.setAttribute('data-cx-ti0', '-1'); e.setAttribute('tabindex', '0'); }       /* backend đặt tabindex=-1 cho phần tử không có disabled */
  }
  function mo(e) {
    if (!e.hasAttribute('data-cx')) return;
    e.removeAttribute('data-cx'); e.removeAttribute('data-chi-xem'); e.removeAttribute('aria-disabled'); e.classList.remove('cx-khoa');
    var m = e.getAttribute('data-cx-mo'); if (m) e.setAttribute('aria-describedby', m); else e.removeAttribute('aria-describedby'); e.removeAttribute('data-cx-mo');
    var tt = e.getAttribute('data-cx-tt'); if (tt === '\u0000') e.removeAttribute('title'); else if (tt != null) e.setAttribute('title', tt); e.removeAttribute('data-cx-tt');
    if (e.getAttribute('data-cx-ro') === '0') e.readOnly = false; e.removeAttribute('data-cx-ro');
    if (e.getAttribute('data-cx-ti')) { e.removeAttribute('tabindex'); e.removeAttribute('data-cx-ti'); }
    if (e.getAttribute('data-cx-ti0')) { e.setAttribute('tabindex', e.getAttribute('data-cx-ti0')); e.removeAttribute('data-cx-ti0'); }
    if (e.getAttribute('data-cx-dis')) { e.disabled = true; e.removeAttribute('data-cx-dis'); }
  }
  function bangRon(v) { return v.matches('body, html'); }
  function bieuNgu(v, muc) {   /* thanh thông báo của vùng */
    var co = v.__cxBanner; if (co && co.isConnected && co.getAttribute('data-muc-banner') === muc) return;
    if (co && co.parentNode) co.parentNode.removeChild(co);
    if (v.getAttribute('data-chi-xem-thongbao') === 'off' || (muc !== 'xem' && muc !== 'khong')) { v.__cxBanner = null; return; }
    var b = document.createElement('div'); b.className = 'msg info cx-banner'; b.setAttribute('role', 'note'); b.setAttribute('data-muc-banner', muc);
    var t = document.createElement('b'); t.textContent = muc === 'xem' ? 'Chỉ xem. ' : 'Không có quyền. '; b.appendChild(t);
    b.appendChild(document.createTextNode(muc === 'xem' ? 'Bạn chỉ có quyền xem chức năng này; các nút và ô dùng để sửa, lưu, xóa bị khóa.' : 'Bạn không có quyền truy cập phần này.'));
    var ben = bangRon(v) ? (document.querySelector('.content') || document.body) : v;
    if (muc === 'khong' && !bangRon(v)) v.parentNode.insertBefore(b, v); else ben.insertBefore(b, ben.firstChild);
    v.__cxBanner = b;
  }
  function apVung(v) {   /* áp trạng thái data-muc của một vùng cho cả cây con */
    var muc = v.getAttribute('data-muc');
    bieuNgu(v, muc);
    if (muc === 'khong') { if (!bangRon(v)) { v.inert = true; v.classList.add('cx-khong'); } }
    else { if (v.inert && v.classList.contains('cx-khong')) v.inert = false; v.classList.remove('cx-khong'); }
    [].forEach.call(v.querySelectorAll(CHON), function (e) { if (canKhoa(e)) khoa(e); else if (e.hasAttribute('data-cx')) mo(e); });
    if (v.matches(CHON)) { if (canKhoa(v)) khoa(v); else if (v.hasAttribute('data-cx')) mo(v); }
  }
  function nangCap(n) {   /* phần tử đã được lớp quyết định của backend đánh dấu data-chi-xem nhưng chưa qua lớp truy cập này */
    if (n.nodeType !== 1) return;
    if (n.hasAttribute('data-chi-xem') && !n.hasAttribute('data-cx')) khoa(n);
    [].forEach.call(n.querySelectorAll('[data-chi-xem]:not([data-cx])'), khoa);
  }
  function quet(goc) {
    var g = goc || document;
    [].forEach.call(g.querySelectorAll ? g.querySelectorAll('[data-muc]') : [], apVung);
    if (g.nodeType === 9 || g.nodeType === 1) nangCap(g.nodeType === 9 ? document.documentElement : g);
    if (g.nodeType === 1 && g.hasAttribute && g.hasAttribute('data-muc')) apVung(g);
  }
  function xuLyThem(n) {   /* nút sinh động: chỉ xử lý nhánh mới thêm */
    if (n.nodeType !== 1) return;
    nangCap(n);
    if (n.hasAttribute('data-muc') || n.querySelector('[data-muc]')) { quet(n); }
    if (phamVi(n) === 'xem') { if (canKhoa(n)) khoa(n); [].forEach.call(n.querySelectorAll(CHON), function (e) { if (canKhoa(e)) khoa(e); }); }
    var v = n.closest('[data-muc]'); if (v && v.getAttribute('data-muc') === 'khong' && !bangRon(v)) bieuNgu(v, 'khong');
  }
  function bao() {
    nenTang(); var l = document.getElementById(LIVE_ID); l.textContent = ''; setTimeout(function () { l.textContent = CHU; }, 30);
    var c = document.querySelector('.cx-toast'); if (c) c.parentNode.removeChild(c);
    var t = document.createElement('div'); t.className = 'cx-toast'; t.setAttribute('aria-hidden', 'true'); t.textContent = 'Chỉ xem: không thể thực hiện thao tác này.'; document.body.appendChild(t);
    clearTimeout(bao._t); bao._t = setTimeout(function () { if (t.parentNode) t.parentNode.removeChild(t); }, 2400);
  }
  function chan(ev) {
    var t = ev.target; if (!t || !t.closest) return;
    var k = t.closest('[data-chi-xem]');
    if (!k && ev.type === 'submit') { var f = ev.target; if (f.matches && f.matches('form') && phamVi(f) === 'xem' && !f.closest('[data-doc]') && f.querySelector('[data-chi-xem]')) k = f; }
    if (!k && ev.type === 'submit' && t.matches && t.matches('[data-cx-form]')) k = t;   /* form POST bị lớp quyết định khóa (xem khối backend bên dưới) */
    if (!k && ev.type === 'click') { var lb = t.closest('label'); if (lb && lb.control && lb.control.hasAttribute('data-chi-xem')) k = lb.control; }   /* bấm nhãn của ô tick bị khóa */
    if (!k) return;
    if (ev.type === 'keydown') {
      var p = ev.key;
      if (p === 'Tab' || p === 'Escape' || ev.ctrlKey || ev.metaKey || ev.altKey || /^F\d+$/.test(p) || ((k.tagName === 'INPUT' || k.tagName === 'TEXTAREA') && k.readOnly && /^(ArrowLeft|ArrowRight|ArrowUp|ArrowDown|Home|End|PageUp|PageDown)$/.test(p)) ) return;   /* cho phép di chuyển, Tab, thoát */
      if (!(p === 'Enter' || p === ' ' || p === 'Spacebar' || p.length === 1 || /^Arrow/.test(p) || p === 'Backspace' || p === 'Delete')) return;
    }
    ev.preventDefault(); ev.stopImmediatePropagation(); ev.stopPropagation();
    if (ev.type === 'click' || ev.type === 'submit' || ev.type === 'keydown' || ev.type === 'change') bao();
  }
  ['click', 'dblclick', 'auxclick', 'mousedown', 'keydown', 'submit', 'change', 'input', 'beforeinput', 'paste', 'drop', 'cut'].forEach(function (n) { document.addEventListener(n, chan, true); });
  /* giữ trạng thái hộp tick/chọn khi bị chặn (click đã preventDefault nên không đổi); select: chặn mở danh sách bằng chuột */

  function chay() {
    quet(document);
    new MutationObserver(function (ds) {
      ds.forEach(function (d) {
        if (d.type === 'attributes') {
          if (d.attributeName === 'data-muc') { quet(document); [].forEach.call(document.querySelectorAll('[data-cx]'), function (x) { if (!canKhoa(x)) mo(x); }); }
          else if (d.attributeName === 'data-chi-xem') nangCap(d.target);
          else { var e = d.target; if (canKhoa(e)) khoa(e); else if (e.hasAttribute('data-cx')) mo(e); }
        }
        else {
          [].forEach.call(d.addedNodes, xuLyThem);
          if ([].some.call(d.removedNodes, function (n) { return n.nodeType === 1 && n.classList.contains('cx-banner'); })) { clearTimeout(chay._t); chay._t = setTimeout(function () { quet(document); }, 0); }   /* trang xóa sạch vùng (vd. ql.js dựng lại nội dung): dựng lại thanh thông báo */
        }
      });
    }).observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-muc', 'data-doc', 'data-cho-phep', 'data-ghi', 'data-chi-xem'] });
  }

  /* ======================================================================================================================================================
     LỚP QUYẾT ĐỊNH (backend, web/chi_xem.py): máy chủ gắn window.CS_QUYEN = {m:'xem'|'', t:[[tiền_tố|regex, 0|1, 'p'|'r'|'e'], ...]} (bảng đường dẫn GHI mà người này
     có/không có quyền, lấy từ core/phan_quyen). Lớp này chỉ QUYẾT ĐỊNH phần tử nào là thao tác ghi bị cấm, rồi gọi khoa() CỦA TỆP NÀY (một hàm khóa duy nhất):
       - form method=POST có action vào đường dẫn bị cấm (hoặc không khai báo mà trang ở mức "xem") -> khóa mọi ô/nút trong form, đánh data-cx-form;
       - trang ở mức "xem": nút ngoài form có data-ghi / onclick gọi fetch,post / nhãn bắt đầu bằng động từ ghi (Xóa, Lưu, Thêm...) -> khóa (ngoại lệ data-doc, data-cho-phep);
       - fetch/XHR ghi tới đường dẫn bị cấm: không gửi lên máy chủ, trả 403 giả + thông báo, đồng thời khóa nút vừa bấm (nút gắn bằng JS mà ta không nhận ra).
     Trang nào dùng vùng data-muc  thì không cần lớp này. BACKEND vẫn là chốt chính. */
  var Q = window.CS_QUYEN;
  if (Q && !window.__csChiXemQD) (function () {
    window.__csChiXemQD = 1;
    var M = Q.m === 'xem', R = [], P = {}, E = {}, cuoi = null;
    (Q.t || []).forEach(function (x) { if (x[2] === 'r') { try { R.push([new RegExp(x[0]), x[1]]); } catch (e) { } } else if (x[2] === 'e') E[x[0]] = x[1]; else P[x[0]] = x[1]; });
    function khop(p, t) { if (t === '/') return p === '/'; var g = t.replace(/\/+$/, ''); return p === t || p.indexOf(g + '/') === 0 || (t.slice(-1) === '-' && p.indexOf(t) === 0); }
    function ghiDuoc(path) {   /* 1 | 0 | null (không khai) - cùng thứ tự với phan_quyen.chuc_nang_cua: đường dẫn chính xác Super, regex, rồi tiền tố dài nhất */
      var p0 = path.replace(/\/+$/, '') || '/';
      if (Object.prototype.hasOwnProperty.call(E, p0)) return E[p0];
      for (var i = 0; i < R.length; i++) if (R[i][0].test(path)) return R[i][1];
      var tot = -1, kq = null;
      for (var t in P) if (Object.prototype.hasOwnProperty.call(P, t) && t.length > tot && khop(path, t)) { tot = t.length; kq = P[t]; }
      return kq;
    }
    function choPhep(path) { var g = ghiDuoc(path); return g === null ? !M : g === 1; }
    function duongDan(u) { try { var x = new URL(u || location.href, location.href); return x.origin === location.origin ? x.pathname : null; } catch (e) { return null; } }
    function banner() {
      if (!M || document.querySelector('.cx-banner')) return;
      var b = document.createElement('div'); b.className = 'msg info cx-banner'; b.setAttribute('role', 'note');
      var t = document.createElement('b'); t.textContent = 'Chỉ xem. '; b.appendChild(t);
      b.appendChild(document.createTextNode('Bạn chỉ có quyền xem chức năng này; các nút và ô dùng để sửa, lưu, xóa bị khóa.'));
      var ben = document.querySelector('.content') || document.body; ben.insertBefore(b, ben.firstChild);
    }
    function xuLyForm(f) {
      if (f.hasAttribute('data-cx-form') || f.hasAttribute('data-doc') || f.hasAttribute('data-cho-phep') || f.closest('[data-doc], [data-cho-phep]')) return;
      if ((f.getAttribute('method') || 'get').toLowerCase() !== 'post') return;
      var p = duongDan(f.getAttribute('action')); if (p === null || choPhep(p)) return;
      f.setAttribute('data-cx-form', '1');
      [].forEach.call(f.querySelectorAll('input,select,textarea,button'), function (c) { if (c.type !== 'hidden' && !c.matches('[data-doc], [data-cho-phep]')) khoa(c); });
    }
    var DONG_TU = null;
    try { DONG_TU = new RegExp('^(xóa|xoá|lưu|thêm|tạo|cài|gỡ|gửi|chạy|áp dụng|cập nhật|đổi|sửa|bật|tắt|khởi động|dừng|thu hồi|cấp|nhập|tải lên|ghi|triển khai|đặt lại|khôi phục|sao lưu|mở khóa|khóa|save|delete|remove|add|create|install|run|apply|update|upload|start|stop|restart)(?![\\p{L}])', 'iu'); } catch (e) { }
    function xuLyNut(b) {
      if (b.hasAttribute('data-cx') || b.matches('[data-doc], [data-cho-phep]') || b.closest('[data-doc], [data-cho-phep]')) return;
      if (b.hasAttribute('data-ghi')) { if (M && !b.closest('[data-muc]')) khoa(b); return; }   /* data-ghi chỉ có tác dụng khi mức hiệu lực của chức năng là 'xem' (trang M, hoặc vùng data-muc=xem do lớp giao diện lo); Toàn quyền/Không: không khóa */
      if (b.closest('form')) return;                                  /* nút trong form: do xuLyForm quyết định */
      if (!M || !b.closest('.content') || b.closest('nav, header, .dock, aside, .chips, .nav, .top') || b.matches('[aria-expanded], .ngr, .gh, .dep-tab, summary')) return;   /* chỉ vùng nội dung; menu/điều hướng/thu-mở KHÔNG BAO GIỜ bị khóa bằng suy đoán nhãn (QA N-B) */
      var oc = b.getAttribute('onclick') || '', txt = (b.textContent || b.value || b.getAttribute('aria-label') || '').trim();
      try { txt = txt.replace(/^[^\p{L}]+/u, ''); } catch (e) { }
      if (/fetch\(|XMLHttpRequest|\.post\(|method\s*:\s*['"]POST/i.test(oc) || (DONG_TU && DONG_TU.test(txt))) khoa(b);
    }
    var NUT = 'button, input[type=button], input[type=submit], .btn, [role=button], [data-ghi]';
    function quetQD(goc) {
      if (!goc || goc.nodeType !== 1) return;
      var fs = (goc.matches('form') ? [goc] : []).concat([].slice.call(goc.querySelectorAll('form'))); fs.forEach(xuLyForm);
      var ns = (goc.matches(NUT) ? [goc] : []).concat([].slice.call(goc.querySelectorAll(NUT)));
      ns.forEach(function (n) { if (n.tagName === 'A' && !n.hasAttribute('data-ghi') && !/^(#|javascript:)?$/.test(n.getAttribute('href') || '')) return; xuLyNut(n); });
    }
    var hang = [], dat = false;
    function lenLich() { if (dat) return; dat = true; (window.requestAnimationFrame || setTimeout)(function () { dat = false; var d = hang; hang = []; d.forEach(quetQD); }); }
    function chay() { banner(); quetQD(document.body); }
    if (window.MutationObserver) new MutationObserver(function (ms) { ms.forEach(function (m) { [].forEach.call(m.addedNodes, function (n) { if (n.nodeType === 1) hang.push(n); }); }); if (hang.length) lenLich(); }).observe(document.documentElement, { childList: true, subtree: true });
    document.addEventListener('click', function (e) { var t = e.target; cuoi = t && t.closest ? t.closest('button, [role=button], a, input') : null; }, true);
    function chanGhi(url, method) { if (!method || /^(GET|HEAD|OPTIONS)$/i.test(method)) return false; var p = duongDan(url); return p !== null && !choPhep(p); }
    function hoc() { if (cuoi && !cuoi.hasAttribute('data-cx') && !cuoi.matches('[data-doc], [data-cho-phep]')) khoa(cuoi); }
    var f0 = window.fetch;
    if (f0) window.fetch = function (u, o) {
      var url = typeof u === 'string' ? u : (u && u.url), method = (o && o.method) || (u && u.method) || 'GET';
      if (chanGhi(url, method)) { bao(); hoc(); return Promise.resolve(new Response(JSON.stringify({ ok: false, loi: CHU }), { status: 403, headers: { 'Content-Type': 'application/json' } })); }
      return f0.apply(this, arguments);
    };
    var xo = window.XMLHttpRequest && XMLHttpRequest.prototype.open, xs = window.XMLHttpRequest && XMLHttpRequest.prototype.send;
    if (xo) {
      XMLHttpRequest.prototype.open = function (m, u) { this.__csm = m; this.__csu = u; return xo.apply(this, arguments); };
      XMLHttpRequest.prototype.send = function () {
        if (chanGhi(this.__csu, this.__csm)) { var x = this; bao(); hoc(); setTimeout(function () { try { x.dispatchEvent(new Event('error')); } catch (e) { } }, 0); return; }
        return xs.apply(this, arguments);
      };
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', chay); else chay();
  })();
  window.CSChiXem = { quet: quet, khoa: khoa, mo: mo, nangCap: nangCap };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', chay); else chay();
})();
