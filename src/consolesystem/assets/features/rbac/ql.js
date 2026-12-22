/* Quản lý người dùng 2.0.10 - giao diện. Giao diện thuần JS, KHÔNG innerHTML với dữ liệu ngoài: mọi chuỗi từ máy chủ (tên, mô tả, ghi chú)
   đi vào bằng textContent / thuộc tính DOM / dataset. Hợp đồng API: 2.0.10/API-QUAN-LY.md. Khởi động: <div id="ql-app" data-trang="users|nhom-nguoi-dung|nhom-vai-tro|tai-khoan|cai-mfa"> */
(function () {
  'use strict';
  var QL = '/quan-ly-nguoi-dung/api/', TK = '/tai-khoan/api';
  var MUC = { khong: 'Không truy cập', xem: 'Chỉ xem', toan: 'Toàn quyền' };
  var csrf = '', ST = {};

  /* ---------- tiện ích DOM ---------- */
  function h(tag, p) {
    var e = document.createElement(tag); p = p || {};
    Object.keys(p).forEach(function (k) {
      var v = p[k]; if (v == null || v === false) return;
      if (k === 'class') e.className = v; else if (k === 'text') e.textContent = v;
      else if (k === 'on') Object.keys(v).forEach(function (ev) { e.addEventListener(ev, v[ev]); });
      else if (k === 'data') Object.keys(v).forEach(function (d) { e.dataset[d] = v[d]; });
      else if (k === 'value') e.value = v; else if (k === 'checked' || k === 'disabled' || k === 'hidden' || k === 'required') e[k] = !!v;
      else e.setAttribute(k, v === true ? '' : v);
    });
    for (var i = 2; i < arguments.length; i++) add(e, arguments[i]);
    return e;
  }
  function add(e, c) { if (c == null || c === false) return; if (Array.isArray(c)) c.forEach(function (x) { add(e, x); }); else e.appendChild(typeof c === 'object' ? c : document.createTextNode(String(c))); }
  function xoaCon(e) { while (e.firstChild) e.removeChild(e.firstChild); return e; }
  var uid_ = 0; function id(p) { return (p || 'ql') + '-' + (++uid_); }
  var SVG_MAT = '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/></svg>';
  var SVG_MUI = '<svg class="mui" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>';
  function svg(s) { var t = document.createElement('template'); t.innerHTML = s; return t.content.firstChild; }   /* chỉ nhận hằng ở trên */
  function gio(t) { if (!t) return 'Chưa đăng nhập'; try { return new Date(t * 1000).toLocaleString('vi-VN', { dateStyle: 'short', timeStyle: 'short' }); } catch (e) { return String(t); } }
  function chuCai(s) { s = String(s || '?').trim(); return (s.charAt(0) || '?').toUpperCase(); }
  function bo(s) { return String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase(); }

  /* ---------- gọi API ---------- */
  function meta() { var m = document.querySelector('meta[name=csrf]'); return m ? m.getAttribute('content') : (window.CS_CSRF || ''); }
  function api(method, url, body) {
    var o = { method: method, credentials: 'same-origin', headers: { 'Accept': 'application/json' } };
    if (method !== 'GET') { o.headers['Content-Type'] = 'application/json'; o.headers['X-CSRF-Token'] = csrf || meta(); o.body = JSON.stringify(body || {}); }
    return fetch(url, o).then(function (r) {
      return r.json().catch(function () { return { ok: false, loi: 'Máy chủ trả về dữ liệu không đọc được (mã ' + r.status + ').' }; })
        .then(function (j) { if (!j || typeof j !== 'object') j = { ok: false, loi: 'Dữ liệu trả về không hợp lệ.' }; if (!r.ok && j.ok !== false) { j.ok = false; j.loi = j.loi || ('Lỗi ' + r.status); } if (j.ok === false && !j.loi) j.loi = 'Thao tác không thành công.'; return j; });
    }).catch(function () { return { ok: false, loi: 'Không kết nối được máy chủ. Kiểm tra mạng rồi thử lại.' }; });
  }

  /* ---------- thông báo nhỏ ---------- */
  function toast(msg, loi) {
    var t = h('div', { class: 'ql-toast' + (loi ? ' loi' : ''), role: loi ? 'alert' : 'status', text: msg }); document.body.appendChild(t);
    setTimeout(function () { if (t.parentNode) t.parentNode.removeChild(t); }, loi ? 6000 : 3200);
  }

  /* ---------- ban phim ao kiosk trong popup (2.0.11, cach cua moPop) ----------
     showModal() lam moi thu ngoai <dialog> "inert": ban phim ao #cpvk + nut #cpvktoggle (gan o body) khong bam duoc, bam vao lai thanh bam nen -> popup dong.
     Mo popup: chuyen 2 phan tu nay VAO popup dang mo; dong: tra ve popup con mo ben duoi (neu co) hoac body. */
  var VK_ID = ['cpvk', 'cpvktoggle'];
  function vkVao(d) { VK_ID.forEach(function (i) { var e = document.getElementById(i); if (e && e.parentNode !== d) d.appendChild(e); }); }
  function vkTra(d) {
    var con = [].filter.call(document.querySelectorAll('dialog.ql-pop[open]'), function (x) { return x !== d; }).pop();
    VK_ID.forEach(function (i) { var e = document.getElementById(i); if (e && e.parentNode === d) (con || document.body).appendChild(e); });
  }

  /* ---------- popup (<dialog>) ----------
     opts: {tieude, mota, than: Node, nut: 'Lưu', nguy: bool, rong: bool, huy: 'Hủy', gui: async () => {ok, loi}, xong: fn, khongNut: bool} */
  function popup(o) {
    var d = h('dialog', { class: 'ql-pop' + (o.rong ? ' rong' : ''), 'aria-labelledby': id('pt') });
    var tid = d.getAttribute('aria-labelledby');
    var loi = h('div', { class: 'msg err ql-loi', role: 'alert' });
    var ok = h('button', { type: 'submit', class: o.nguy ? 'red' : '', text: o.nut || 'Lưu' });
    var huy = h('button', { type: 'button', class: 'gray', text: o.huy || 'Hủy', on: { click: function () { d.close(); } } });
    var f = h('form', { novalidate: true, on: { submit: function (ev) {
      ev.preventDefault();
      if (!o.gui) { d.close(); if (o.xong) o.xong(); return; }
      loi.textContent = ''; ok.disabled = true; var cu = ok.textContent; ok.textContent = 'Đang xử lý…';
      Promise.resolve(o.gui()).then(function (r) {
        ok.disabled = false; ok.textContent = cu;
        if (r && r.ok === false) { loi.textContent = r.loi || 'Không thành công.'; if (r.focus && r.focus.focus) r.focus.focus(); return; }
        d.close(); if (o.xong) o.xong(r);
      });
    } } },
      h('div', { class: 'ql-pop-dau' }, h('h3', { id: tid, text: o.tieude }), o.mota ? h('p', { text: o.mota }) : null),
      h('div', { class: 'ql-pop-than' }, o.than, loi),
      h('div', { class: 'ql-pop-chan' }, o.khongNut ? h('button', { type: 'button', class: 'gray', text: 'Đóng', on: { click: function () { d.close(); } } }) : [huy, ok]));
    d.appendChild(f);
    d.addEventListener('close', function () { vkTra(d); if (d.parentNode) d.parentNode.removeChild(d); if (o.dong) o.dong(); });
    d.addEventListener('click', function (e) { if (e.target === d) d.close(); });
    document.body.appendChild(d); d.showModal(); vkVao(d);
    /* thao tác phá hủy: focus vào Hủy (sổ tay phong cách mục 6); còn lại vào ô nhập đầu tiên */
    var dau = o.nguy ? huy : (d.querySelector('input:not([type=hidden]):not([disabled]), select, textarea') || ok);
    dau.focus(); return d;
  }

  /* ---------- ô nhập ---------- */
  function truong(nhan, input, goiY) {
    if (!input.id) input.id = id('o');
    var w = h('div', {}, h('label', { for: input.id, text: nhan }), input);
    if (goiY) { var g = h('div', { class: 'ql-goi-y', id: input.id + '-gy', text: goiY }); input.setAttribute('aria-describedby', g.id); w.appendChild(g); }
    return w;
  }
  function o(type, name, p) { p = p || {}; p.type = type; p.name = name; if (type === 'password') p.autocomplete = p.autocomplete || 'new-password'; if (type === 'text') { p.autocomplete = p.autocomplete || 'off'; p.autocapitalize = 'none'; p.spellcheck = 'false'; } return h('input', p); }
  function oMatKhau(name, ac) {
    var i = o('password', name, { autocomplete: ac || 'new-password', id: id('mk') });
    var n = h('button', { type: 'button', class: 'btn gray small', 'data-doc': '', 'aria-label': 'Hiện mật khẩu', title: 'Hiện mật khẩu' });
    n.appendChild(svg(SVG_MAT));
    n.addEventListener('click', function () { var hien = i.type === 'password'; i.type = hien ? 'text' : 'password'; var t = hien ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'; n.setAttribute('aria-label', t); n.title = t; });
    return { input: i, node: h('div', { class: 'ql-mk' }, i, n) };
  }
  function truongMK(nhan, name, ac, goiY) { var m = oMatKhau(name, ac); var w = h('div', {}, h('label', { for: m.input.id, text: nhan }), m.node); if (goiY) w.appendChild(h('div', { class: 'ql-goi-y', text: goiY })); return { input: m.input, node: w }; }
  function chonNhieu(ds, chon, ten) {   /* ds: [{id, ten}] */
    var w = h('div', { class: 'ql-chon', role: 'group' });
    ds.forEach(function (x) { var c = h('input', { type: 'checkbox', value: x.id, name: ten, checked: chon.indexOf(x.id) >= 0 }); w.appendChild(h('label', {}, c, h('span', { text: x.ten }))); });
    return w;
  }
  function giaTri(w) { return [].map.call(w.querySelectorAll('input:checked'), function (c) { return c.value; }); }
  function tag(text, cls) { return h('span', { class: 'ql-tag ' + (cls || ''), text: text }); }
  function trong(tieu, mota) { return h('div', { class: 'ql-rong' }, h('b', { text: tieu }), mota || ''); }
  function nutBtn(text, cls, fn, extra) { var p = extra || {}; p.type = 'button'; p.class = 'btn ' + (cls || ''); p.text = text; p.on = { click: fn }; return h('button', p); }

  /* ---------- dữ liệu dùng chung ---------- */
  function tai(cacMuc) {   /* cacMuc: tên các nguồn cần */
    var nguon = { dm: QL + 'danh-muc', users: QL + 'users', vt: QL + 'nhom-vai-tro', nd: QL + 'nhom-nguoi-dung' };
    return Promise.all(cacMuc.map(function (k) { return api('GET', nguon[k]); })).then(function (rs) {
      for (var i = 0; i < rs.length; i++) if (!rs[i].ok) return { loi: rs[i].loi };
      var kq = {}; cacMuc.forEach(function (k, i) { kq[k] = rs[i]; });
      if (kq.dm) csrf = kq.dm.csrf || csrf;
      return kq;
    });
  }
  function me() { return api('GET', TK).then(function (r) { return r.ok ? r.ten : ''; }); }
  function loiTrang(root, msg, lai) { xoaCon(root).appendChild(h('div', { class: 'msg err', role: 'alert' }, h('b', { text: 'Không tải được dữ liệu. ' }), msg, ' ', nutBtn('Thử lại', 'gray small', lai, { 'data-doc': '' }))); }
  var quanLyNho = null;   /* nhớ kết quả thăm dò "có quyền quản lý người dùng?" */
  function dieuHuong(act, root) {   /* 4 tab: Users / User Groups / Role Management (chỉ Super Admin) + Tài khoản (mọi người dùng) */
    var tatCa = [['users', 'Users', '/quan-ly-nguoi-dung/users'], ['nhom-nguoi-dung', 'User Groups', '/quan-ly-nguoi-dung/nhom-nguoi-dung'], ['nhom-vai-tro', 'Role Management', '/quan-ly-nguoi-dung/nhom-vai-tro'], ['tai-khoan', 'Tài khoản', '/tai-khoan']];
    var nav = h('nav', { class: 'dep-tabs', 'aria-label': 'Quản lý người dùng' });
    function ve(quanLy) {
      xoaCon(nav);
      tatCa.filter(function (x) { return quanLy || x[0] === 'tai-khoan'; }).forEach(function (x) { nav.appendChild(h('a', { class: 'dep-tab' + (x[0] === act ? ' on' : ''), href: x[2], text: x[1], 'aria-current': x[0] === act ? 'page' : null })); });
    }
    var at = root && root.dataset.quanLy;      /* backend gắn data-quan-ly="1" (Super Admin) hoặc "0" lên #ql-app của trang Tài khoản */
    if (act !== 'tai-khoan' || at === '1') quanLyNho = true; else if (at === '0') quanLyNho = false;
    if (quanLyNho !== null) ve(quanLyNho);
    else { ve(false); api('GET', QL + 'danh-muc').then(function (r) { quanLyNho = !!r.ok; if (r.ok) { csrf = r.csrf || csrf; ve(true); } }); }   /* chưa có thuộc tính thì thăm dò (người thường nhận 403, không sao) */
    return nav;
  }
  function tenHienThi(cn) { return cn.cha === 'ag' ? 'Cài phần mềm qua agent › ' + cn.ten : cn.ten; }

  /* =====================================================================  USERS  */
  function trangUsers(root) {
    var loc = '';
    function vai(u) { return u.nhom_vai_tro.map(function (r) { return ST.vtTen[r] || r; }); }
    function ve() {
      var ds = ST.users.filter(function (u) { return !loc || bo(u.ten).indexOf(bo(loc)) >= 0; });
      xoaCon(ST.vung);
      if (!ST.users.length) { ST.vung.appendChild(trong('Chưa có người dùng nào', 'Bấm “Thêm user” để tạo tài khoản đầu tiên.')); return; }
      if (!ds.length) { ST.vung.appendChild(trong('Không có người dùng nào khớp “' + loc + '”', 'Thử từ khóa khác.')); return; }
      var tb = h('tbody');
      ds.forEach(function (u) { tb.appendChild(hang(u)); });
      ST.vung.appendChild(h('div', { class: 'tbl-scroll' }, h('table', { class: 'ql-bang' },
        h('thead', {}, h('tr', {}, ['Người dùng', 'Nhóm quyền / nhóm người dùng', 'Trạng thái', 'Thao tác'].map(function (t) { return h('th', { scope: 'col', text: t }); }))), tb)));
    }
    function hang(u) {
      var loai = u.loai === 'linux' ? 'Tài khoản hệ điều hành' : (u.loai === 'azure' ? 'Azure' : 'Local');
      var tr = h('tr', { class: u.trang_thai === 'chan' ? 'chan' : '' });
      var huyHieu = [];
      if (u.super_admin) huyHieu.push(tag('Super Admin', 'nhan khongcham'));
      if (u.goc) huyHieu.push(tag('Tài khoản gốc', 'vang khongcham'));
      var vt = vai(u), nd = u.nhom_nguoi_dung.map(function (g) { return ST.ndTen[g] || g; });
      var mfa = u.mfa_da_cai ? tag('MFA: đã cài', 'xanh') : (u.mfa_bat_buoc ? tag('MFA: chờ cài', 'vang') : tag('MFA: không bắt buộc', ''));
      tr.appendChild(h('td', { data: { c: 'ten' } }, h('div', { class: 'ql-ten' }, h('span', { class: 'ql-ava', 'aria-hidden': 'true', text: chuCai(u.ten) }),
        h('div', { style: 'min-width:0' }, h('b', { text: u.ten }), h('small', { text: loai + ' · ' + (u.dang_nhap_cuoi ? 'đăng nhập ' + gio(u.dang_nhap_cuoi) : 'chưa đăng nhập') }), huyHieu.length ? h('div', { class: 'ql-chips', style: 'margin-top:4px' }, huyHieu) : null))));
      var chipNhom = vt.map(function (t) { return tag(t, 'nhan khongcham'); }).concat(nd.map(function (t) { return tag(t, 'khongcham'); }));
      tr.appendChild(h('td', { data: { c: 'nhom', nhan: 'Nhóm quyền và nhóm người dùng' } }, chipNhom.length ? h('div', { class: 'ql-chips' }, chipNhom) : (u.super_admin ? h('span', { class: 'ql-ghi', text: 'Toàn quyền' }) : '—')));
      tr.appendChild(h('td', { data: { c: 'tt', nhan: 'Trạng thái' } }, h('div', { class: 'ql-chips' }, u.trang_thai === 'chan' ? tag('Bị chặn', 'do') : tag('Hoạt động', 'xanh'), mfa)));
      var ten = u.ten, hd = [nutBtn('Sửa', 'gray small', function () { popSua(u); }, { 'aria-label': 'Sửa ' + ten }), nutBtn('Quyền', 'gray small', function () { popQuyen(u); }, { 'aria-label': 'Xem quyền của ' + ten, 'data-doc': '' })];
      if (!u.goc) {
        hd.push(nutBtn(u.trang_thai === 'chan' ? 'Mở chặn' : 'Chặn', 'gray small', function () { popChan(u); }, { 'aria-label': (u.trang_thai === 'chan' ? 'Mở chặn ' : 'Chặn ') + ten }));
        hd.push(nutBtn('Xóa', 'red small', function () { popMatKhauXN(u, { tieude: 'Xóa người dùng “' + u.ten + '”', mota: 'Xóa vĩnh viễn tài khoản này, các phiên đang mở bị đóng. Không hoàn tác được.', nut: 'Xóa user', nguy: true, url: 'xoa' }); }, { 'aria-label': 'Xóa ' + ten }));
      }
      tr.appendChild(h('td', { class: 'ql-hd' }, h('div', { class: 'ql-hanh-dong' }, hd)));
      return tr;
    }
    function lai() { return tai(['users', 'vt', 'nd', 'dm']).then(function (kq) {
      if (kq.loi) return loiTrang(ST.vung, kq.loi, function () { lai(); });
      ST.users = kq.users.users; ST.vt = kq.vt.nhom; ST.dm = kq.dm; ST.vtTen = {}; ST.vt.forEach(function (r) { ST.vtTen[r.rid] = r.ten; }); ST.ndTen = {}; kq.nd.nhom.forEach(function (g) { ST.ndTen[g.gid] = g.ten; }); ve();
    }); }

    /* --- Thêm user --- */
    function popThem() {
      var ten = o('text', 'ten', { required: true, maxlength: 64, autocomplete: 'off', pattern: '[a-z0-9._@-]{3,64}' }), mk = truongMK('Mật khẩu', 'mat_khau', 'new-password', 'Từ 8 đến 256 ký tự.'), mk2 = truongMK('Nhập lại mật khẩu', 'mat_khau2', 'new-password');
      var mfa = h('input', { type: 'checkbox', checked: true, name: 'mfa' });
      var vt = chonNhieu(ST.vt.map(function (r) { return { id: r.rid, ten: r.ten }; }), [], 'vt');
      var loai = h('div', { class: 'ql-tuy-loai', role: 'radiogroup', 'aria-label': 'Loại đăng nhập' },
        h('label', {}, h('input', { type: 'radio', name: 'loai', value: 'local', checked: true }), h('span', {}, 'Local', h('small', { text: 'Tên đăng nhập + mật khẩu' }))),
        h('label', {}, h('input', { type: 'radio', name: 'loai', value: 'azure', disabled: true }), h('span', {}, 'Azure', h('small', { text: 'Có ở phiên bản kế tiếp' }))));
      var than = h('div', {}, h('div', { class: 'ql-nhan-nho', style: 'margin-top:12px', text: 'Loại đăng nhập' }), loai,
        truong('Tên đăng nhập', ten, '3–64 ký tự: a-z, 0-9, dấu chấm, gạch dưới, @, gạch nối. Ví dụ: long.vd'), mk.node, mk2.node,
        h('div', { class: 'ql-chon', style: 'margin-top:14px' }, h('label', {}, mfa, h('span', { text: 'Bắt buộc cài MFA ở lần đăng nhập đầu' }))),
        h('div', { class: 'ql-nhan-nho', style: 'margin-top:16px', text: 'Nhóm quyền (Role Management)' }),
        ST.vt.length ? vt : h('p', { class: 'ql-ghi', text: 'Chưa có nhóm quyền nào. Tạo ở mục Role Management; có thể gán sau.' }));
      popup({ tieude: 'Thêm user mới', mota: 'Người dùng nhận quyền của các nhóm quyền được chọn (và của nhóm người dùng sau này).', than: than, nut: 'Tạo user',
        gui: function () {
          if (mk.input.value !== mk2.input.value) return { ok: false, loi: 'Hai ô mật khẩu chưa giống nhau.', focus: mk2.input };
          if (!/^[a-z0-9._@-]{3,64}$/.test(ten.value)) return { ok: false, loi: 'Tên đăng nhập phải từ 3 đến 64 ký tự: a-z, 0-9, . _ @ -', focus: ten };
          if (mk.input.value.length < 8) return { ok: false, loi: 'Mật khẩu cần ít nhất 8 ký tự.', focus: mk.input };
          return api('POST', QL + 'users', { ten: ten.value, loai: 'local', mat_khau: mk.input.value, mfa_bat_buoc: mfa.checked, nhom_vai_tro: giaTri(vt) });
        }, xong: function () { toast('Đã tạo user “' + ten.value + '”.'); lai(); } });
    }

    /* --- Sửa user --- */
    function popSua(u) {
      var ten = o('text', 'ten', { value: u.ten, maxlength: 64, disabled: u.loai !== 'local' || u.goc }), mfa = h('input', { type: 'checkbox', checked: u.mfa_bat_buoc, name: 'mfa' });
      var vt = chonNhieu(ST.vt.map(function (r) { return { id: r.rid, ten: r.ten }; }), u.nhom_vai_tro, 'vt');
      var nguy = [];
      if (u.loai === 'local') nguy.push(nutBtn('Đặt mật khẩu mới', 'gray small', function () { popDatMK(u); }));
      if (u.mfa_da_cai) nguy.push(nutBtn('Đặt lại MFA', 'gray small', function () { popMatKhauXN(u, { tieude: 'Đặt lại MFA của “' + u.ten + '”', mota: 'Xóa bí mật MFA hiện tại, mọi phiên đang mở của người này bị đóng. Lần đăng nhập sau họ phải cài lại MFA.', nut: 'Đặt lại MFA', nguy: true, url: 'dat-lai-mfa' }); }));
      if (u.can_ma_ghi_danh) nguy.push(nutBtn(u.ma_ghi_danh_con_han ? 'Cấp lại mã ghi danh MFA' : 'Cấp mã ghi danh MFA', 'gray small', function () { popCapMa(u); }));
      if (!u.goc) nguy.push(nutBtn(u.super_admin ? 'Hạ quyền Super Admin' : 'Cấp quyền Super Admin', u.super_admin ? 'gray small' : 'red small', function () {
        popMatKhauXN(u, { tieude: (u.super_admin ? 'Hạ quyền Super Admin của “' : 'Cấp quyền Super Admin cho “') + u.ten + '”', mota: u.super_admin ? 'Người này sẽ chỉ còn quyền theo các nhóm được gán.' : 'Super Admin có MỌI quyền, kể cả quản lý người dùng, cập nhật, sao lưu và terminal máy này. Chỉ cấp cho người thật sự cần.', nut: u.super_admin ? 'Hạ quyền' : 'Cấp Super Admin', nguy: !u.super_admin, url: 'super-admin', du: { bat: !u.super_admin } }); }));
      var than = h('div', {}, truong('Tên đăng nhập', ten, u.loai === 'local' && !u.goc ? '' : 'Tài khoản này không đổi tên được.'),
        h('div', { class: 'ql-nhan-nho', style: 'margin-top:16px', text: 'Nhóm quyền (Role Management)' }), vt,
        h('div', { class: 'ql-chon', style: 'margin-top:14px' }, h('label', {}, mfa, h('span', { text: 'Bắt buộc cài MFA' }))),
        nguy.length ? h('div', { class: 'ql-nguy' }, h('div', { class: 'ql-nhan-nho', text: 'Thao tác nhạy cảm (cần nhập lại mật khẩu của bạn)' }), h('div', { class: 'ql-hanh-dong' }, nguy)) : null);
      popup({ tieude: 'Sửa user “' + u.ten + '”', than: than, nut: 'Lưu thay đổi',
        gui: function () {
          var b = {}, vtm = giaTri(vt);
          if (!ten.disabled && ten.value !== u.ten) b.ten = ten.value;
          if (mfa.checked !== u.mfa_bat_buoc) b.mfa_bat_buoc = mfa.checked;
          if (vtm.slice().sort().join() !== u.nhom_vai_tro.slice().sort().join()) b.nhom_vai_tro = vtm;
          if (!Object.keys(b).length) return { ok: true, khongDoi: true };
          return api('POST', QL + 'users/' + encodeURIComponent(u.uid) + '/sua', b);
        }, xong: function (r) { if (!r || !r.khongDoi) toast('Đã lưu thay đổi cho “' + u.ten + '”.'); lai(); } });
    }
    function popDatMK(u) {
      var mk = truongMK('Mật khẩu mới', 'mat_khau', 'new-password', 'Từ 8 đến 256 ký tự.'), mt = truongMK('Mật khẩu của bạn (để xác nhận)', 'mat_khau_cua_toi', 'current-password');
      popup({ tieude: 'Đặt mật khẩu mới cho “' + u.ten + '”', mota: 'Mọi phiên đang mở của người này bị đóng. Hãy báo mật khẩu mới qua kênh riêng.', than: h('div', {}, mk.node, mt.node), nut: 'Đặt mật khẩu',
        gui: function () { if (mk.input.value.length < 8) return { ok: false, loi: 'Mật khẩu mới cần ít nhất 8 ký tự.', focus: mk.input }; if (!mt.input.value) return { ok: false, loi: 'Nhập mật khẩu của bạn để xác nhận.', focus: mt.input };
          return api('POST', QL + 'users/' + encodeURIComponent(u.uid) + '/mat-khau', { mat_khau: mk.input.value, mat_khau_cua_toi: mt.input.value }); },
        xong: function () { toast('Đã đặt mật khẩu mới cho “' + u.ten + '”.'); lai(); } });
    }
    /* xác nhận bằng cách nhập lại mật khẩu của người đang thao tác: xóa user, đặt lại MFA, cấp/hạ Super Admin */
    function popMatKhauXN(u, c) {
      var mt = truongMK('Mật khẩu của bạn (để xác nhận)', 'mat_khau_cua_toi', 'current-password', 'Tài khoản linux: nhập mật khẩu hệ điều hành của chính bạn.');
      popup({ tieude: c.tieude, mota: c.mota, than: mt.node, nut: c.nut, nguy: c.nguy,
        gui: function () { if (!mt.input.value) return { ok: false, loi: 'Nhập mật khẩu của bạn để xác nhận.', focus: mt.input }; var b = c.du || {}; b.mat_khau_cua_toi = mt.input.value; return api('POST', QL + 'users/' + encodeURIComponent(u.uid) + '/' + c.url, b); },
        xong: function () { toast('Đã thực hiện: ' + c.nut + ' (“' + u.ten + '”).'); document.querySelectorAll('dialog.ql-pop[open]').forEach(function (d) { d.close(); }); lai(); } });
    }
    function popCapMa(u) {
      var mt = truongMK('Mật khẩu của bạn (để xác nhận)', 'mat_khau_cua_toi', 'current-password', 'Tài khoản linux: nhập mật khẩu hệ điều hành của chính bạn.'), kq;
      popup({ tieude: 'Cấp mã ghi danh MFA cho “' + u.ten + '”', mota: 'Người này phải nhập mã này mới cài được ứng dụng xác thực. Mã dùng một lần, hết hạn sau 24 giờ; cấp lại thì mã cũ mất hiệu lực. Hãy đưa mã cho đúng người (trực tiếp hoặc kênh riêng).', than: mt.node, nut: 'Cấp mã',
        gui: function () { if (!mt.input.value) return { ok: false, loi: 'Nhập mật khẩu của bạn để xác nhận.', focus: mt.input }; return api('POST', QL + 'users/' + encodeURIComponent(u.uid) + '/cap-ma-ghi-danh', { mat_khau_cua_toi: mt.input.value }).then(function (r) { kq = r; return r; }); },
        xong: function () { document.querySelectorAll('dialog.ql-pop[open]').forEach(function (d) { d.close(); });
          popup({ tieude: 'Mã ghi danh của “' + u.ten + '”', mota: 'Chỉ hiện MỘT lần. Đóng cửa sổ này là không xem lại được (khi đó hãy cấp mã mới).', than: h('p', { style: 'font:600 28px/1.2 monospace;letter-spacing:.08em;text-align:center;margin:18px 0;user-select:all', text: kq.ma }), khongNut: true });
          lai(); } });
    }
    function popChan(u) {
      var chan = u.trang_thai !== 'chan';
      popup({ tieude: (chan ? 'Chặn “' : 'Mở chặn “') + u.ten + '”', mota: chan ? 'Người này bị đăng xuất ngay và không đăng nhập lại được cho đến khi mở chặn. Dữ liệu và nhóm quyền được giữ nguyên.' : 'Người này đăng nhập lại được với quyền cũ.',
        than: h('div'), nut: chan ? 'Chặn' : 'Mở chặn', nguy: chan, gui: function () { return api('POST', QL + 'users/' + encodeURIComponent(u.uid) + (chan ? '/chan' : '/mo-chan'), {}); },
        xong: function () { toast((chan ? 'Đã chặn “' : 'Đã mở chặn “') + u.ten + '”.'); lai(); } });
    }
    function popQuyen(u) {
      var than = h('div', {}, h('p', { class: 'ql-ghi', text: 'Đang tải quyền…' }));
      var d = popup({ tieude: 'Quyền của “' + u.ten + '”', mota: 'Mức hiệu lực = mức cao nhất trong mọi nhóm quyền (gán trực tiếp và qua nhóm người dùng).', than: than, rong: true, khongNut: true });
      api('GET', QL + 'users/' + encodeURIComponent(u.uid) + '/quyen').then(function (r) {
        xoaCon(than);
        if (!r.ok) { than.appendChild(h('div', { class: 'msg err', role: 'alert', text: r.loi })); return; }
        if (r.super_admin) than.appendChild(h('div', { class: 'msg info' }, h('b', { text: 'Super Admin: ' }), 'có toàn quyền ở mọi chức năng, kể cả các mục chỉ dành cho Super Admin (' + (ST.dm.co_dinh_super_admin || []).join(', ') + ').'));
        var nhom = {}; (ST.dm.chuc_nang || []).forEach(function (cn) { (nhom[cn.nhom] = nhom[cn.nhom] || []).push(cn); });
        var ul = h('ul', { class: 'ql-quyen-ds' });
        Object.keys(nhom).forEach(function (g) {
          ul.appendChild(h('li', { class: 'ql-nhom-cn', style: 'display:block', text: g }));
          nhom[g].forEach(function (cn) {
            var q = (r.quyen || {})[cn.id] || {}, m = r.super_admin ? 'toan' : (q.muc || 'khong');
            ul.appendChild(h('li', {}, h('span', {}, tenHienThi(cn), q.nguon && !r.super_admin ? h('small', { text: 'Từ nhóm: ' + q.nguon }) : null), tag(MUC[m], m === 'toan' ? 'nhan' : (m === 'xem' ? 'xanh' : ''))));
            if (cn.id === 'camera' && m === 'toan' && !r.super_admin) ul.appendChild(h('li', {}, h('span', { text: 'Camera được xem: ' + ((r.camera || []).map(function (c) { var x = (ST.dm.camera || []).filter(function (y) { return y.id === c; })[0]; return x ? x.ten : c; }).join(', ') || 'chưa tick camera nào') })));
            if (cn.id === 'zabbix' && m === 'toan' && !r.super_admin) ul.appendChild(h('li', {}, h('span', { text: 'Nhóm máy Zabbix được xem: ' + ((r.zabbix || []).map(function (c) { var x = (ST.dm.zabbix || []).filter(function (y) { return y.id === c; })[0]; return x ? x.ten : c; }).join(', ') || 'chưa tick nhóm máy nào') })));
            (ST.dm.tuy_chon || []).filter(function (t) { return t.thuoc === cn.id && (r.tuy_chon || {})[t.id] != null; }).forEach(function (t) { ul.appendChild(h('li', {}, h('span', {}, t.ten), tag(r.tuy_chon[t.id] || r.super_admin ? 'Có' : 'Không', r.tuy_chon[t.id] ? 'nhan' : ''))); });
          });
        });
        than.appendChild(ul);
      });
    }

    xoaCon(root); root.setAttribute('aria-busy', 'true');
    ST.vung = h('div', { 'aria-live': 'polite' }, h('p', { class: 'ql-ghi', text: 'Đang tải…' }));
    var tim = h('input', { type: 'search', class: 'ql-tim', placeholder: 'Tìm theo tên…', 'aria-label': 'Tìm người dùng theo tên', autocomplete: 'off', on: { input: function () { loc = tim.value; if (ST.users) ve(); } } });
    root.appendChild(dieuHuong('users', root));
    root.appendChild(h('div', { class: 'card' }, h('div', { class: 'ql-dau' }, h('p', { class: 'ql-ghi', style: 'margin:0', text: 'Tạo, sửa, chặn và gán quyền cho người dùng.' }),
      h('div', { class: 'ql-cong-cu' }, tim, nutBtn('Thêm user', '', function () { if (!ST.vt) return; popThem(); }))), ST.vung));
    lai().then(function () { root.removeAttribute('aria-busy'); });
  }

  /* =====================================================================  USER GROUPS  */
  function trangNhomND(root) {
    var sel = null;
    function nhom() { return ST.nd.filter(function (g) { return g.gid === sel; })[0]; }
    function veDS() {
      xoaCon(ST.ds);
      if (!ST.nd.length) { ST.ds.appendChild(trong('Chưa có nhóm nào', 'Bấm “Tạo nhóm” để gom người dùng lại.')); return; }
      ST.nd.forEach(function (g) {
        ST.ds.appendChild(h('button', { type: 'button', class: 'ql-muc', 'data-doc': '', 'aria-current': g.gid === sel ? 'true' : 'false', on: { click: function () { sel = g.gid; veDS(); veCT(); } } },
          h('b', { text: g.ten }), h('small', { text: g.mo_ta || 'Không có mô tả' }), h('small', { text: g.thanh_vien.length + ' thành viên · ' + g.nhom_vai_tro.length + ' nhóm quyền' })));
      });
    }
    function veCT() {
      xoaCon(ST.ct); var g = nhom();
      if (!g) { ST.ct.appendChild(trong('Chọn một nhóm', 'Chọn nhóm bên trái để xem thành viên và nhóm quyền.')); return; }
      var tv = h('ul', { class: 'ql-thanh-vien' });
      g.thanh_vien.forEach(function (u) { var ten = ST.uTen[u] || u; tv.appendChild(h('li', {}, h('span', { text: ten }), nutBtn('Bỏ', 'gray small', function () { thanhVien(g, [], [u]); }, { 'aria-label': 'Bỏ ' + ten + ' khỏi nhóm' }))); });
      var con = ST.users.filter(function (u) { return g.thanh_vien.indexOf(u.uid) < 0; });
      var chon = h('select', { 'aria-label': 'Chọn người dùng để thêm', id: id('s') }, h('option', { value: '', text: '— Chọn người dùng để thêm —' }), con.map(function (u) { return h('option', { value: u.uid, text: u.ten }); }));
      var vt = chonNhieu(ST.vt.map(function (r) { return { id: r.rid, ten: r.ten }; }), g.nhom_vai_tro, 'vt');
      ST.ct.appendChild(h('div', { class: 'card ql-ct' }, h('h3', { text: g.ten }), h('p', { class: 'ql-mota', text: g.mo_ta || 'Không có mô tả.' }),
        h('div', { class: 'ql-khoi' }, h('div', { class: 'ql-nhan-nho', text: 'Thành viên (' + g.thanh_vien.length + ')' }), g.thanh_vien.length ? tv : h('p', { class: 'ql-ghi', text: 'Chưa có thành viên nào.' }),
          h('div', { class: 'ql-them-hang' }, chon, nutBtn('Thêm', '', function () { if (!chon.value) { chon.focus(); return; } thanhVien(g, [chon.value], []); }))),
        h('div', { class: 'ql-khoi' }, h('div', { class: 'ql-nhan-nho', text: 'Nhóm quyền được gán' }), h('p', { class: 'ql-ghi', text: 'Thành viên tự nhận quyền của mọi nhóm quyền được chọn dưới đây.' }),
          ST.vt.length ? vt : h('p', { class: 'ql-ghi', text: 'Chưa có nhóm quyền nào (tạo ở Role Management).' }),
          h('div', { class: 'ql-hanh-dong', style: 'margin-top:12px' }, nutBtn('Lưu nhóm quyền', '', function () { luuVaiTro(g, giaTri(vt)); }))),
        h('div', { class: 'ql-khoi' }, nutBtn('Xóa nhóm', 'red small', function () { popXoa(g); }))));
    }
    function thanhVien(g, them, bot) { api('POST', QL + 'nhom-nguoi-dung/' + encodeURIComponent(g.gid) + '/thanh-vien', { them: them, bot: bot }).then(function (r) { if (!r.ok) return toast(r.loi, true); toast(them.length ? 'Đã thêm thành viên.' : 'Đã bỏ thành viên.'); lai(); }); }
    function luuVaiTro(g, ds) { api('POST', QL + 'nhom-nguoi-dung/' + encodeURIComponent(g.gid) + '/vai-tro', { nhom_vai_tro: ds }).then(function (r) { if (!r.ok) return toast(r.loi, true); toast('Đã lưu nhóm quyền cho “' + g.ten + '”.'); lai(); }); }
    function popXoa(g) { popup({ tieude: 'Xóa nhóm “' + g.ten + '”', mota: 'Thành viên không bị xóa nhưng mất quyền nhận từ nhóm này.', than: h('div'), nut: 'Xóa nhóm', nguy: true, gui: function () { return api('POST', QL + 'nhom-nguoi-dung/' + encodeURIComponent(g.gid) + '/xoa', {}); }, xong: function () { toast('Đã xóa nhóm.'); sel = null; lai(); } }); }
    function popTao() {
      var ten = o('text', 'ten', { required: true, maxlength: 80 }), mt = h('input', { type: 'text', name: 'mo_ta', maxlength: 200, autocomplete: 'off' });
      var vt = chonNhieu(ST.vt.map(function (r) { return { id: r.rid, ten: r.ten }; }), [], 'vt');
      popup({ tieude: 'Tạo User Group', than: h('div', {}, truong('Tên nhóm', ten, 'Ví dụ: Nhóm kỹ thuật, Trực ca đêm.'), truong('Mô tả (không bắt buộc)', mt), ST.vt.length ? h('div', {}, h('div', { class: 'ql-nhan-nho', style: 'margin-top:16px', text: 'Gán nhóm quyền ngay (không bắt buộc)' }), vt) : null), nut: 'Tạo nhóm',
        gui: function () { if (!ten.value.trim()) return { ok: false, loi: 'Nhập tên nhóm.', focus: ten }; return api('POST', QL + 'nhom-nguoi-dung', { ten: ten.value.trim(), mo_ta: mt.value.trim(), nhom_vai_tro: giaTri(vt) }); },
        xong: function (r) { toast('Đã tạo nhóm “' + ten.value.trim() + '”.'); sel = r.gid; lai(); } });
    }
    function lai() { return tai(['nd', 'users', 'vt']).then(function (kq) {
      if (kq.loi) return loiTrang(ST.ct, kq.loi, function () { lai(); });
      ST.nd = kq.nd.nhom; ST.users = kq.users.users; ST.vt = kq.vt.nhom; ST.uTen = {}; ST.users.forEach(function (u) { ST.uTen[u.uid] = u.ten; });
      if (!nhom()) sel = ST.nd.length ? ST.nd[0].gid : null; veDS(); veCT();
    }); }
    xoaCon(root); root.setAttribute('aria-busy', 'true');
    ST.ds = h('div', { class: 'ql-ds' }); ST.ct = h('div', { 'aria-live': 'polite' }, h('p', { class: 'ql-ghi', text: 'Đang tải…' }));
    root.appendChild(dieuHuong('nhom-nguoi-dung', root));
    root.appendChild(h('div', { class: 'msg info' }, h('b', { text: 'User Group ≠ nhóm quyền. ' }), 'User Group là tổ chức người dùng (ví dụ “Kỹ thuật”). Role Management định nghĩa quyền. Gán nhóm quyền cho User Group thì mọi thành viên tự nhận quyền đó; mức hiệu lực là mức cao nhất.'));
    root.appendChild(h('div', { class: 'ql-dau' }, h('p', { class: 'ql-ghi', style: 'margin:0', text: 'Gom người dùng thành nhóm và gán nhóm quyền cho cả nhóm.' }), nutBtn('Tạo nhóm', '', function () { if (!ST.vt) return; popTao(); })));
    root.appendChild(h('div', { class: 'ql-hai' }, ST.ds, ST.ct));
    lai().then(function () { root.removeAttribute('aria-busy'); });
  }

  /* =====================================================================  ROLE MANAGEMENT  */
  function trangVaiTro(root) {
    var sel = null, ban = null, dirty = false, meUid = null;
    function goc() { return ST.vt.filter(function (r) { return r.rid === sel; })[0]; }
    function chonNhom(rid) { sel = rid; var g = goc(); ban = g ? JSON.parse(JSON.stringify({ ten: g.ten, mo_ta: g.mo_ta, quyen: g.quyen || {}, tuy_chon: g.tuy_chon || {}, camera: g.camera || [], zabbix: g.zabbix || [] })) : null; dirty = false; veDS(); veCT(); }
    function veDS() {
      xoaCon(ST.ds);
      ST.vt.forEach(function (r) {
        var n = Object.keys(r.quyen || {}).filter(function (k) { return r.quyen[k] !== 'khong'; }).length;
        ST.ds.appendChild(h('button', { type: 'button', class: 'ql-muc', 'data-doc': '', 'aria-current': r.rid === sel ? 'true' : 'false', on: { click: function () { if (r.rid === sel) return; doiNhom(r.rid); } } },
          h('b', { text: r.ten }), h('small', { text: r.mo_ta || 'Không có mô tả' }), h('small', { text: n + ' chức năng được cấp' + (r.tao_san ? ' · tạo sẵn' : '') })));
      });
    }
    function doiNhom(rid) { if (!dirty) return chonNhom(rid); popup({ tieude: 'Bỏ thay đổi chưa lưu?', mota: 'Nhóm đang sửa có thay đổi chưa lưu. Chuyển sang nhóm khác sẽ mất các thay đổi này.', than: h('div'), nut: 'Bỏ thay đổi', nguy: true, huy: 'Ở lại', gui: null, xong: function () { chonNhom(rid); } }); }
    function chuaMinh() {   /* nhóm quyền đang sửa có áp cho chính người đang đăng nhập? */
      if (!meUid) return false; var u = ST.users.filter(function (x) { return x.uid === meUid; })[0]; if (!u) return false; if (u.nhom_vai_tro.indexOf(sel) >= 0) return true;
      return ST.nd.some(function (g) { return g.thanh_vien.indexOf(meUid) >= 0 && g.nhom_vai_tro.indexOf(sel) >= 0; });
    }
    function bo3(cn) {
      var kieu = cn.so_muc === 2 ? ['khong', 'toan'] : ['khong', 'xem', 'toan'], hien = (ban.quyen[cn.id]) || 'khong';
      var w = h('div', { class: 'ql-muc3', role: 'radiogroup', 'aria-label': 'Mức quyền: ' + tenHienThi(cn) });
      kieu.forEach(function (m) {
        var nutM = h('button', { type: 'button', role: 'radio', 'aria-label': MUC[m] + ': ' + tenHienThi(cn), 'aria-checked': hien === m ? 'true' : 'false', tabindex: hien === m ? '0' : '-1', data: { m: m },
          on: { click: function () { dat(cn, m, w); }, keydown: function (e) {
            var i = kieu.indexOf(hien); var k = e.key; if (k !== 'ArrowRight' && k !== 'ArrowLeft' && k !== 'ArrowDown' && k !== 'ArrowUp') return; e.preventDefault();
            var j = (k === 'ArrowRight' || k === 'ArrowDown') ? Math.min(kieu.length - 1, i + 1) : Math.max(0, i - 1); dat(cn, kieu[j], w, true); } } });
        if (m === 'khong') nutM.appendChild(h('span', { class: 'l-dai', text: MUC[m] })), nutM.appendChild(h('span', { class: 'l-ngan', 'aria-hidden': 'true', text: 'Không' })); else nutM.appendChild(document.createTextNode(MUC[m]));
        w.appendChild(nutM);
      });
      return w;
    }
    function dat(cn, m, w, giuFocus) {
      if ((ban.quyen[cn.id] || 'khong') === m) return; ban.quyen[cn.id] = m; markDirty();
      [].forEach.call(w.children, function (b) { var on = b.dataset.m === m; b.setAttribute('aria-checked', on ? 'true' : 'false'); b.tabIndex = on ? 0 : -1; if (on && giuFocus) b.focus(); });
      capNhatTong();
    }
    function markDirty() { dirty = true; if (ST.thanhLuu) { ST.thanhLuu.querySelector('.ql-dirty').hidden = false; ST.thanhLuu.querySelector('[data-lu]').disabled = false; } }
    function duocCap(c) { return (ban.quyen[c.id] || 'khong') !== 'khong'; }
    function capNhatTong() {
      document.querySelectorAll('[data-tong-ag]').forEach(function (t) { var ds = ST.dm.chuc_nang.filter(function (c) { return c.cha === 'ag'; }); t.textContent = ds.filter(duocCap).length + '/' + ds.length + ' tab được cấp'; });
      document.querySelectorAll('[data-tong-nhom]').forEach(function (t) { var ds = ST.dm.chuc_nang.filter(function (c) { return c.nhom === t.dataset.tongNhom; }); t.textContent = ds.filter(duocCap).length + '/' + ds.length + ' chức năng được cấp'; });
      document.querySelectorAll('[data-con-cua]').forEach(function (p) { p.hidden = !duocCap({ id: p.dataset.conCua }); });
    }
    function gapNhom(khoa, lop, ten, tong, mo, than) {   /* nut thu/mo; nho trang thai khi ve lai hoac doi sang nhom quyen khac */
      if (!ST.gap) ST.gap = {}; if (khoa in ST.gap) mo = ST.gap[khoa];
      than.id = id('gap'); than.hidden = !mo;
      return h('button', { type: 'button', class: 'ql-gap' + lop, 'aria-expanded': mo ? 'true' : 'false', 'aria-controls': than.id, on: { click: function (e) { mo = !mo; ST.gap[khoa] = mo; e.currentTarget.setAttribute('aria-expanded', mo ? 'true' : 'false'); than.hidden = !mo; } } }, svg(SVG_MUI), ten, tong);
    }
    function veCT() {
      xoaCon(ST.ct); var g = goc();
      if (!g) { ST.ct.appendChild(trong('Chưa có nhóm quyền', 'Bấm “Nhóm mới” để tạo.')); return; }
      var nhom = [], map = {}; ST.dm.chuc_nang.forEach(function (cn) { if (!map[cn.nhom]) { map[cn.nhom] = []; nhom.push(cn.nhom); } map[cn.nhom].push(cn); });
      var mt = h('div', { class: 'ql-ma-tran' }), agDaVe = false;
      nhom.forEach(function (ng) {
        var thanNg = h('div', { class: 'ql-gap-than', role: 'group', 'aria-label': ng });
        mt.appendChild(gapNhom('nhom:' + ng, ' ql-nhom-cn', ng, h('span', { class: 'ql-tag khongcham', data: { tongNhom: ng } }), true, thanNg)); mt.appendChild(thanNg);
        map[ng].forEach(function (cn) {
          if (cn.cha === 'ag') {
            if (!agDaVe) { agDaVe = true;
              var than = h('div', { class: 'ql-gap-than' });
              thanNg.appendChild(gapNhom('ag', '', 'Cài phần mềm qua agent', h('span', { class: 'ql-tag khongcham', 'data-tong-ag': '', text: '' }), false, than)); thanNg.appendChild(than);
              ST.dm.chuc_nang.filter(function (c) { return c.cha === 'ag'; }).forEach(function (c) { than.appendChild(dong(c, true)); });
            }
            return;
          }
          thanNg.appendChild(dong(cn, false));
        });
      });
      ST.thanhLuu = h('div', { class: 'ql-thanh-luu' }, nutBtn('Lưu nhóm', '', function () { luu(); }, { 'data-lu': '', disabled: !dirty }), nutBtn('Hoàn tác', 'gray', function () { chonNhom(sel); toast('Đã bỏ các thay đổi chưa lưu.'); }), h('span', { class: 'ql-dirty', hidden: !dirty, role: 'status', text: 'Có thay đổi chưa lưu' }));
      ST.ct.appendChild(h('div', { class: 'card ql-ct' }, h('div', { class: 'ql-dau', style: 'margin-bottom:6px; align-items:flex-start' }, h('div', { style: 'min-width:0;flex:1 1 240px' }, h('h3', { text: ban.ten }), h('p', { class: 'ql-mota', style: 'margin:0', text: ban.mo_ta || 'Không có mô tả.' }),
          h('div', { class: 'ql-chips', style: 'margin-top:8px' }, g.tao_san ? tag('Tạo sẵn từ 2.0.9', 'vang khongcham') : null, chuaMinh() ? tag('Áp cho chính bạn', 'nhan khongcham') : null)),
          h('div', { class: 'ql-hanh-dong' }, nutBtn('Sửa tên / mô tả', 'gray small', function () { popTen(); }), nutBtn('Xóa nhóm', 'red small', function () { popXoa(); }, { disabled: !!g.tao_san, title: g.tao_san ? 'Nhóm tạo sẵn không xóa được' : null }))),
        h('div', { class: 'msg warn', style: 'margin:10px 0' }, h('b', { text: 'Lưu ý: ' }), '“Toàn quyền” gồm cả quyền xóa. “Toàn quyền” ở Quản lý máy trạm nghĩa là chạy được lệnh trên mọi máy trạm. Chức năng không ghi mức “Chỉ xem” chỉ có hai mức: Không truy cập hoặc Toàn quyền.'),
        mt, ST.dm.co_dinh_super_admin && ST.dm.co_dinh_super_admin.length ? h('p', { class: 'ql-ghi ql-co-dinh' }, h('b', { text: 'Chỉ Super Admin, không giao được: ' }), ST.dm.co_dinh_super_admin.join(', '), '.') : null, ST.thanhLuu));
      capNhatTong();
    }
    function oCamera() {   /* tick camera duoc xem; camera da tick nhung khong con trong Frigate van hien de bo tick */
      var phu = h('div', { class: 'ql-cn-phu', role: 'group', 'aria-label': 'Camera được xem', data: { conCua: 'camera' } }), ds = (ST.dm.camera || []).slice();
      ban.camera.forEach(function (c) { if (!ds.some(function (x) { return x.id === c; })) ds.push({ id: c, ten: c + ' (không còn trong Frigate)' }); });
      if (!ds.length) phu.appendChild(h('span', { class: 'ql-cn-gc', text: 'Chưa có camera. Bật Camera ở Hệ thống dịch vụ rồi thêm camera trong mục Camera.' }));
      ds.forEach(function (c) {
        var cb = h('input', { type: 'checkbox', checked: ban.camera.indexOf(c.id) >= 0, on: { change: function () { ban.camera = ban.camera.filter(function (x) { return x !== c.id; }); if (cb.checked) ban.camera.push(c.id); markDirty(); } } });
        phu.appendChild(h('label', { class: 'ql-tuy-chon' }, cb, h('span', { text: c.ten })));
      });
      return phu;
    }
    function oZabbix() {   /* tick NHOM MAY Zabbix duoc xem (luu theo ma); nhom da tick nhung khong con trong Zabbix van hien de bo tick */
      var phu = h('div', { class: 'ql-cn-phu', role: 'group', 'aria-label': 'Nhóm máy Zabbix được xem', data: { conCua: 'zabbix' } }), ds = (ST.dm.zabbix || []).slice();
      ban.zabbix.forEach(function (c) { if (!ds.some(function (x) { return x.id === c; })) ds.push({ id: c, ten: 'Nhóm đã xóa (mã ' + c + ')' }); });
      if (!ds.length) phu.appendChild(h('span', { class: 'ql-cn-gc', text: 'Chưa có nhóm máy. Bật Zabbix ở Hệ thống dịch vụ rồi tạo nhóm máy trong mục Zabbix.' }));
      else if (ST.dm.zabbix_doc_duoc === false) phu.appendChild(h('span', { class: 'ql-cn-gc', text: 'Zabbix đang tắt: đây là danh sách nhóm máy nhớ lần gần nhất.' }));
      ds.forEach(function (c) {
        var cb = h('input', { type: 'checkbox', checked: ban.zabbix.indexOf(c.id) >= 0, on: { change: function () { ban.zabbix = ban.zabbix.filter(function (x) { return x !== c.id; }); if (cb.checked) ban.zabbix.push(c.id); markDirty(); } } });
        phu.appendChild(h('label', { class: 'ql-tuy-chon' }, cb, h('span', { text: c.ten })));
      });
      return phu;
    }
    function dong(cn, con) {
      var r = h('div', { class: 'ql-cn' + (con ? ' con' : '') }, h('div', { style: 'min-width:0' }, h('span', { class: 'ql-cn-ten', text: cn.ten }), cn.ghi_chu ? h('span', { class: 'ql-cn-gc', text: cn.ghi_chu }) : null), bo3(cn));
      var tcs = (ST.dm.tuy_chon || []).filter(function (t) { return t.thuoc === cn.id; });
      if (tcs.length) { var phu = h('div', { class: 'ql-cn-phu', data: { conCua: cn.id } }); tcs.forEach(function (t) {
        var cb = h('input', { type: 'checkbox', checked: !!ban.tuy_chon[t.id], on: { change: function () { ban.tuy_chon[t.id] = cb.checked; markDirty(); canh.hidden = !cb.checked; } } });
        var canh = h('div', { class: 'msg warn', style: 'margin:0', hidden: !ban.tuy_chon[t.id], text: t.canh_bao || '' });
        phu.appendChild(h('label', { class: 'ql-tuy-chon' }, cb, h('span', { text: t.ten }))); phu.appendChild(canh); }); r.appendChild(phu); }
      if (cn.id === 'camera') r.appendChild(oCamera());
      if (cn.id === 'zabbix') r.appendChild(oZabbix());
      return r;
    }
    function luu() {
      var go = function () { api('POST', QL + 'nhom-vai-tro/' + encodeURIComponent(sel) + '/luu', { ten: ban.ten, mo_ta: ban.mo_ta, quyen: ban.quyen, tuy_chon: ban.tuy_chon, camera: ban.camera, zabbix: ban.zabbix }).then(function (r) { if (!r.ok) return toast(r.loi, true); toast('Đã lưu nhóm “' + ban.ten + '”.'); dirty = false; lai(sel); }); };
      if (chuaMinh()) popup({ tieude: 'Nhóm này đang áp cho chính bạn', mota: 'Nếu hạ quyền, bạn có thể mất quyền vào chức năng đang dùng (kể cả trang này nếu không phải Super Admin). Tiếp tục lưu?', than: h('div'), nut: 'Lưu nhóm', nguy: true, huy: 'Quay lại', gui: null, xong: go });
      else go();
    }
    function popTen() {
      var ten = o('text', 'ten', { value: ban.ten, maxlength: 80, required: true }), mt = h('input', { type: 'text', name: 'mo_ta', value: ban.mo_ta || '', maxlength: 200, autocomplete: 'off' });
      popup({ tieude: 'Sửa tên và mô tả nhóm quyền', than: h('div', {}, truong('Tên nhóm', ten), truong('Mô tả', mt)), nut: 'Áp dụng',
        gui: function () { if (!ten.value.trim()) return { ok: false, loi: 'Nhập tên nhóm.', focus: ten }; ban.ten = ten.value.trim(); ban.mo_ta = mt.value.trim(); return { ok: true }; },
        xong: function () { markDirty(); veCT(); toast('Nhớ bấm “Lưu nhóm” để ghi lại.'); } });
    }
    function popXoa() { var g = goc(); if (g.tao_san) return; popup({ tieude: 'Xóa nhóm quyền “' + g.ten + '”', mota: 'Người dùng và User Group đang dùng nhóm này sẽ mất quyền từ nhóm.', than: h('div'), nut: 'Xóa nhóm', nguy: true, gui: function () { return api('POST', QL + 'nhom-vai-tro/' + encodeURIComponent(g.rid) + '/xoa', {}); }, xong: function () { toast('Đã xóa nhóm quyền.'); dirty = false; lai(null); } }); }
    function popMoi() {
      var ten = o('text', 'ten', { required: true, maxlength: 80 }), mt = h('input', { type: 'text', name: 'mo_ta', maxlength: 200, autocomplete: 'off' });
      popup({ tieude: 'Nhóm quyền mới', mota: 'Nhóm mới bắt đầu với mức “Không truy cập” ở mọi chức năng. Chỉnh mức rồi bấm “Lưu nhóm”.', than: h('div', {}, truong('Tên nhóm', ten, 'Ví dụ: Kỹ thuật viên, Trực ca.'), truong('Mô tả (không bắt buộc)', mt)), nut: 'Tạo nhóm',
        gui: function () { if (!ten.value.trim()) return { ok: false, loi: 'Nhập tên nhóm.', focus: ten }; return api('POST', QL + 'nhom-vai-tro', { ten: ten.value.trim(), mo_ta: mt.value.trim(), quyen: {}, tuy_chon: {} }); },
        xong: function (r) { toast('Đã tạo nhóm “' + ten.value.trim() + '”.'); lai(r.rid); } });
    }
    function lai(chon) { return Promise.all([tai(['vt', 'dm', 'users', 'nd']), me()]).then(function (kk) {
      var kq = kk[0]; if (kq.loi) return loiTrang(ST.ct, kq.loi, function () { lai(chon); });
      ST.vt = kq.vt.nhom; ST.dm = kq.dm; ST.users = kq.users.users; ST.nd = kq.nd.nhom; var m = ST.users.filter(function (u) { return u.ten === kk[1]; })[0]; meUid = m ? m.uid : null;
      var muon = chon === undefined ? sel : chon; if (!ST.vt.some(function (r) { return r.rid === muon; })) muon = ST.vt.length ? ST.vt[0].rid : null; chonNhom(muon);
    }); }
    xoaCon(root); root.setAttribute('aria-busy', 'true'); ST.ds = h('div', { class: 'ql-ds' }); ST.ct = h('div', { 'aria-live': 'polite' }, h('p', { class: 'ql-ghi', text: 'Đang tải…' }));
    window.addEventListener('beforeunload', function (e) { if (dirty) { e.preventDefault(); e.returnValue = ''; } });
    root.appendChild(dieuHuong('nhom-vai-tro', root));
    root.appendChild(h('div', { class: 'ql-dau' }, h('p', { class: 'ql-ghi', style: 'margin:0', text: 'Nhóm quyền: mỗi chức năng có mức Không truy cập, Chỉ xem hoặc Toàn quyền.' }), nutBtn('Nhóm mới', '', function () { if (!ST.vt) return; popMoi(); })));
    root.appendChild(h('div', { class: 'ql-hai' }, ST.ds, ST.ct));
    lai().then(function () { root.removeAttribute('aria-busy'); });
  }

  /* =====================================================================  TÀI KHOẢN + MFA  */
  function khungMFA(r, nutXN, loiNode) {   /* r = {bi_mat, uri}. Có nutXN (trang cài MFA bắt buộc): nút Xác nhận nằm NGAY dưới ô mã để bàn phím ảo không che (N3) */
    var qr = h('div', { class: 'ql-qr', role: 'img', 'aria-label': 'Mã QR để quét bằng ứng dụng xác thực' });
    try { if (typeof qrcode !== 'function') throw 0; var q = qrcode(0, 'M'); q.addData(r.uri); q.make(); var n = q.getModuleCount(), d = '', s = 'http://www.w3.org/2000/svg';
      for (var y = 0; y < n; y++) for (var x = 0; x < n; x++) if (q.isDark(y, x)) d += 'M' + x + ' ' + y + 'h1v1h-1z';
      var sv = document.createElementNS(s, 'svg'); sv.setAttribute('viewBox', '0 0 ' + n + ' ' + n); sv.setAttribute('shape-rendering', 'crispEdges'); sv.setAttribute('aria-hidden', 'true');
      var p = document.createElementNS(s, 'path'); p.setAttribute('d', d); p.setAttribute('fill', '#000'); sv.appendChild(p); qr.appendChild(sv);
    } catch (e) { qr.textContent = 'Không dựng được mã QR. Dùng khóa bên dưới.'; qr.style.fontSize = '13px'; qr.style.color = '#222'; qr.style.textAlign = 'center'; }
    var khoa = h('code', { text: r.bi_mat }), cp = nutBtn('Sao chép khóa', 'gray small', function () { try { navigator.clipboard.writeText(r.bi_mat).then(function () { toast('Đã sao chép khóa.'); }, function () { toast('Không sao chép được, hãy chọn và chép tay.', true); }); } catch (e) { toast('Không sao chép được, hãy chọn và chép tay.', true); } });
    var ma = o('text', 'ma', { inputmode: 'numeric', maxlength: 6, autocomplete: 'one-time-code', class: 'ql-ma-so', id: id('ma'), pattern: '[0-9]{6}', placeholder: '000000' });
    return { node: h('div', {}, h('div', { class: 'ql-buoc' }, h('span', { class: 'stt', text: '1' }, ''), h('div', {}, h('h4', { text: 'Cài ứng dụng xác thực' }), h('p', { class: 'ql-ghi', text: 'Google Authenticator, Microsoft Authenticator, Aegis hoặc ứng dụng TOTP bất kỳ.' }))),
      h('div', { class: 'ql-buoc' }, h('span', { class: 'stt', text: '2' }), h('div', {}, h('h4', { text: 'Quét mã QR hoặc nhập khóa' }), qr, h('div', { class: 'ql-khoa' }, khoa, cp), h('p', { class: 'ql-ghi', text: 'Không quét được? Chọn “Nhập khóa thiết lập” trong ứng dụng rồi gõ khóa trên (mã 6 số, đổi mỗi 30 giây).' }))),
      h('div', { class: 'ql-buoc' }, h('span', { class: 'stt', text: '3' }), h('div', {}, h('h4', { text: 'Nhập mã 6 số để xác nhận' }), truong('Mã xác nhận', ma, nutXN ? '' : 'Nếu báo sai mà mã đúng: kiểm tra giờ trên máy Console (giờ lệch làm mã sai).'), nutXN ? h('div', { class: 'ql-xn-hang' }, nutXN) : null, loiNode || null, nutXN ? h('p', { class: 'ql-ghi', text: 'Nếu báo sai mà mã đúng: kiểm tra giờ trên máy Console (giờ lệch làm mã sai).' }) : null))), ma: ma };
  }
  function xacNhanMFA(ma) { if (!/^[0-9]{6}$/.test(ma.value.trim())) return Promise.resolve({ ok: false, loi: 'Mã gồm đúng 6 chữ số.', focus: ma }); return api('POST', TK + '/mfa/xac-nhan', { ma: ma.value.trim() }); }

  function trangTaiKhoan(root) {
    var T;
    function ve() {
      xoaCon(root);
      root.appendChild(dieuHuong('tai-khoan', root));
      var canhGoc = document.getElementById('ql-canh-goc'); if (canhGoc) canhGoc.hidden = T.mfa.da_cai;
      var mfaTT = T.mfa.da_cai ? tag('Đã bật', 'xanh') : (T.mfa.bat_buoc ? tag('Bắt buộc, chưa cài', 'vang') : tag('Chưa bật', ''));
      root.appendChild(h('div', { class: 'card ql-the-tk' }, h('h3', { text: 'Thông tin' }), h('p', {}, 'Đăng nhập với tên ', h('b', { text: T.ten }), ' · ', T.loai === 'linux' ? 'tài khoản hệ điều hành' : 'tài khoản Local')));
      if (T.doi_mat_khau_duoc) {
        var cu = truongMK('Mật khẩu hiện tại', 'cu', 'current-password'), moi = truongMK('Mật khẩu mới', 'moi', 'new-password', 'Từ 8 đến 256 ký tự.'), moi2 = truongMK('Nhập lại mật khẩu mới', 'moi2', 'new-password');
        var ma = o('text', 'ma_mfa', { inputmode: 'numeric', maxlength: 6, autocomplete: 'one-time-code', pattern: '[0-9]{6}' }), loi = h('div', { class: 'msg err', role: 'alert', style: 'margin:12px 0', hidden: true }), nut = h('button', { type: 'submit', text: 'Đổi mật khẩu' });
        var f = h('form', { novalidate: true, on: { submit: function (e) { e.preventDefault(); loi.hidden = true;
          var sai = function (t, el) { loi.textContent = t; loi.hidden = false; el.focus(); };
          if (!cu.input.value) return sai('Nhập mật khẩu hiện tại.', cu.input); if (moi.input.value.length < 8) return sai('Mật khẩu mới cần ít nhất 8 ký tự.', moi.input); if (moi.input.value !== moi2.input.value) return sai('Hai ô mật khẩu mới chưa giống nhau.', moi2.input);
          if (T.mfa.da_cai && !/^[0-9]{6}$/.test(ma.value.trim())) return sai('Nhập mã MFA gồm 6 chữ số.', ma);
          nut.disabled = true; api('POST', TK + '/mat-khau', { cu: cu.input.value, moi: moi.input.value, ma_mfa: T.mfa.da_cai ? ma.value.trim() : '' }).then(function (r) { nut.disabled = false;
            if (!r.ok) return sai(r.loi, cu.input); toast('Đã đổi mật khẩu. Các thiết bị khác phải đăng nhập lại.'); f.reset(); }); } } },
          cu.node, moi.node, moi2.node, T.mfa.da_cai ? truong('Mã MFA hiện tại', ma, 'Mã 6 số trong ứng dụng xác thực.') : null, loi, h('div', { style: 'margin-top:14px' }, nut));
        root.appendChild(h('div', { class: 'card ql-the-tk' }, h('h3', { text: 'Đổi mật khẩu' }), f));
      } else root.appendChild(h('div', { class: 'card ql-the-tk' }, h('h3', { text: 'Mật khẩu' }), h('p', { class: 'ql-ghi', text: 'Tài khoản này dùng mật khẩu của hệ điều hành trên máy Console. Hãy đổi mật khẩu trực tiếp trên máy (lệnh passwd); trang web chưa hỗ trợ.' })));
      var bd = T.mfa.da_cai ? nutBtn('Đổi thiết bị xác thực', 'gray', popDoi) : nutBtn('Cài MFA', '', popCai);
      root.appendChild(h('div', { class: 'card ql-the-tk' }, h('h3', { text: 'Xác thực hai bước (MFA)' }), h('p', {}, 'Trạng thái: ', mfaTT), (T.mfa.da_cai && T.mfa.cai_luc) ? h('p', { class: 'ql-ghi', text: 'MFA được thiết lập lúc ' + new Date(T.mfa.cai_luc * 1000).toLocaleString() + ' từ địa chỉ ' + (T.mfa.cai_ip || 'không rõ') + '. Nếu không phải bạn, hãy báo quản trị viên ngay.' }) : null, h('p', { class: 'ql-ghi', text: 'Mỗi lần đăng nhập, ngoài mật khẩu cần thêm mã 6 số từ ứng dụng xác thực trên điện thoại. Quên điện thoại: nhờ Super Admin đặt lại MFA.' }), bd));
    }
    function hienCai(r) {
      var k = khungMFA(r); popup({ tieude: 'Cài xác thực hai bước', than: k.node, nut: 'Xác nhận và bật', rong: true, gui: function () { return xacNhanMFA(k.ma); }, xong: function () { toast('Đã bật MFA.'); lai(); } });
    }
    function popCai() { api('POST', TK + '/mfa/cai', {}).then(function (r) { if (!r.ok) return toast(r.loi, true); hienCai(r); }); }
    function popDoi() {
      var ma = o('text', 'ma_hien_tai', { inputmode: 'numeric', maxlength: 6, autocomplete: 'one-time-code', pattern: '[0-9]{6}' }); var kq;
      popup({ tieude: 'Đổi thiết bị xác thực', mota: 'Nhập mã hiện tại để tạo khóa mới. Khóa cũ vẫn dùng được cho đến khi bạn xác nhận khóa mới.', than: truong('Mã MFA hiện tại', ma), nut: 'Tiếp tục',
        gui: function () { if (!/^[0-9]{6}$/.test(ma.value.trim())) return { ok: false, loi: 'Mã gồm đúng 6 chữ số.', focus: ma }; return api('POST', TK + '/mfa/doi', { ma_hien_tai: ma.value.trim() }).then(function (r) { kq = r; return r; }); }, xong: function () { hienCai(kq); } });
    }
    function lai() { return api('GET', TK).then(function (r) { if (!r.ok) return loiTrang(root, r.loi, lai); T = r; ve(); }); }
    xoaCon(root).appendChild(h('p', { class: 'ql-ghi', text: 'Đang tải…' })); lai();
  }

  function trangCaiMFA(root, maGD) {   /* màn hình cài MFA bắt buộc (trước khi vào được trang khác). Người bị ép MFA cần MÃ GHI DANH do quản trị viên cấp */
    xoaCon(root).appendChild(h('p', { class: 'ql-ghi', text: 'Đang chuẩn bị mã…' }));
    api('POST', TK + '/mfa/cai', { ma_ghi_danh: maGD || '' }).then(function (r) {
      if (!r.ok && r.can_ma) {
        var o1 = o('text', 'ma_ghi_danh', { maxlength: 10, autocomplete: 'off', autocapitalize: 'characters', placeholder: 'XXXX-XXXX' }), l1 = h('div', { class: 'msg err', role: 'alert', hidden: !maGD, style: 'margin:12px 0', text: maGD ? r.loi : '' });
        var f1 = h('form', { novalidate: true, on: { submit: function (e) { e.preventDefault(); if (!o1.value.trim()) { l1.textContent = 'Nhập mã ghi danh do quản trị viên cấp.'; l1.hidden = false; o1.focus(); return; } trangCaiMFA(root, o1.value.trim()); } } },
          truong('Mã ghi danh', o1, 'Quản trị viên phải cấp mã này cho bạn trước khi bạn cài ứng dụng xác thực.'), l1, h('button', { type: 'submit', text: 'Tiếp tục' }));
        xoaCon(root).appendChild(h('div', { class: 'card ql-the-tk' }, h('div', { class: 'msg info' }, 'Tài khoản này bắt buộc bật xác thực hai bước (MFA). Hãy nhờ quản trị viên cấp “mã ghi danh”.'), f1, h('p', {}, h('a', { href: '/logout', text: 'Đăng xuất' }))));
        o1.focus();
        return;
      }
      if (!r.ok) return loiTrang(root, r.loi, function () { trangCaiMFA(root); });
      var loi = h('div', { class: 'msg err', role: 'alert', hidden: true, style: 'margin:12px 0' }), nut = h('button', { type: 'submit', text: 'Xác nhận và tiếp tục' }), k = khungMFA(r, nut, loi);
      var f = h('form', { novalidate: true, on: { submit: function (e) { e.preventDefault(); loi.hidden = true; nut.disabled = true;
        xacNhanMFA(k.ma).then(function (x) { nut.disabled = false; if (!x.ok) { loi.textContent = x.loi; loi.hidden = false; k.ma.focus(); return; } location.href = root.dataset.tiep || '/'; }); } } }, k.node);
      xoaCon(root).appendChild(h('div', { class: 'card ql-the-tk' },
        h('div', { class: 'msg info' }, 'Quản trị viên yêu cầu bật MFA cho tài khoản này. Hoàn tất 3 bước dưới đây để vào Console.'), f,
        h('p', { class: 'ql-ghi', text: 'Tải lại trang sẽ phải nhập lại mã ghi danh và tạo khóa mới; khi đó hãy xóa mục cũ trong ứng dụng xác thực.' }), h('p', {}, h('a', { href: '/logout', text: 'Đăng xuất' }))), h('div', { class: 'ql-vk-cho', 'aria-hidden': 'true' }));
    });
  }

  var BAN = { 'users': trangUsers, 'nhom-nguoi-dung': trangNhomND, 'nhom-vai-tro': trangVaiTro, 'tai-khoan': trangTaiKhoan, 'cai-mfa': trangCaiMFA };
  function chay() { var r = document.getElementById('ql-app'); if (!r) return; var f = BAN[r.dataset.trang]; if (f) f(r); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', chay); else chay();
})();
