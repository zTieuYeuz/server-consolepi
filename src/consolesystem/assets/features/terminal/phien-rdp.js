/* 2.0.11 B2 — tab "Remote Desktop" trong trang Phiên. Mẫu chạy thử (nối API thật: xem README).
   Quy tắc: dữ liệu ngoài chỉ đi qua textContent/thuộc tính; không bao giờ nhận hay hiện mật khẩu (API chỉ có co_mat_khau). */
(function(){
  'use strict';
  var $ = function(i){ return document.getElementById(i); };
  var DS = [], NHOM = [], NHOM_DEM = {}, GUACD = null, FILE = null, KQ = null, LOC = 'tat_ca', MO_SAU_LUU = null;
  var HDR = {'X-Console-Pi':'fetch'};

  function h(tag, attrs, con){
    var e = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function(k){
      var v = attrs[k]; if (v == null || v === false) return;
      if (k === 'text') e.textContent = v; else if (k === 'cls') e.className = v; else e.setAttribute(k, v === true ? '' : v);
    });
    (con || []).forEach(function(c){ if (c != null) e.appendChild(typeof c === 'string' ? document.createTextNode(c) : c); });
    return e;
  }
  function icon(ten){ var t = document.getElementById('rd-ic-' + ten); return t ? t.content.firstElementChild.cloneNode(true) : null; }
  function json(r){ return r.json().catch(function(){ return {ok:false, loi:'Máy chủ trả lời không hợp lệ (mã ' + r.status + ').'}; }); }
  function api(u, du){
    var o = du ? {method:'POST', headers:Object.assign({'Content-Type':'application/json'}, HDR), body:JSON.stringify(du)} : {};
    return fetch(u, o).then(json);
  }
  function guiForm(u, fd){ return fetch(u, {method:'POST', headers:HDR, body:fd}).then(json); }
  function bao(t, loai){ var b = $('rd-bao'); b.hidden = !t; b.className = 'msg ' + (loai || 'warn'); b.textContent = t || ''; }
  function moTa(p){
    var u = p.user ? p.user + '@' : '', c = p.port && String(p.port) !== '3389' ? ':' + p.port : '';
    return u + p.host + c + (p.domain ? ' · ' + p.domain : '');
  }

  /* Bàn phím ảo của Console (#cpvk, #cpvktoggle) gắn ở body: khi <dialog> mở bằng showModal() thì body bị "inert",
     bấm phím ảo không gõ được vào popup (kiosk cảm ứng). Mở popup: chuyển 2 phần tử đó VÀO popup; đóng: trả về body. */
  function moPop(d){
    d.showModal();
    ['cpvk', 'cpvktoggle'].forEach(function(id){ var e = document.getElementById(id); if (e && e.parentNode !== d) d.appendChild(e); });
    vkCho(d);
  }
  /* Bàn phím hiện: popup dời lên trên, cao tối đa = màn hình - bàn phím, tự cuộn tới ô đang gõ (không bị phím che). */
  var VK_OB = window.MutationObserver ? new MutationObserver(function(){ var d = document.querySelector('dialog.rd-pop[open]'); if (d) vkCho(d); }) : null;
  function vkCho(d){
    var kb = document.getElementById('cpvk'), on = !!(kb && kb.classList.contains('on'));
    d.classList.toggle('vk', on); d.style.setProperty('--vk', on ? kb.offsetHeight + 'px' : '0px');
    if (kb && VK_OB && !kb._rdOb){ kb._rdOb = 1; VK_OB.observe(kb, {attributes:true, attributeFilter:['class']}); }
    var a = document.activeElement;
    if (on && a && d.contains(a) && a.scrollIntoView) a.scrollIntoView({block:'nearest'});
  }
  document.querySelectorAll('dialog.rd-pop').forEach(function(d){
    d.addEventListener('close', function(){
      var mo = document.querySelector('dialog.rd-pop[open]');
      ['cpvk', 'cpvktoggle'].forEach(function(id){ var e = document.getElementById(id); if (e && e.parentNode === d) (mo || document.body).appendChild(e); });
    });
  });

  /* ---------- thanh tab Terminal / Remote Desktop ---------- */
  var TABS = [$('pt-t-term'), $('pt-t-rdp')];
  function chonTab(t, dat){
    TABS.forEach(function(x){
      var on = x === t; x.classList.toggle('on', on); x.setAttribute('aria-selected', on ? 'true' : 'false');
      x.tabIndex = on ? 0 : -1; $(x.getAttribute('aria-controls')).hidden = !on;
    });
    if (dat !== false) try { history.replaceState(null, '', t.id === 'pt-t-rdp' ? '#rdp' : location.pathname + location.search); } catch(e){}
    if (t.id === 'pt-t-rdp') taiLai();
  }
  TABS.forEach(function(t, i){
    t.addEventListener('click', function(){ chonTab(t); });
    t.addEventListener('keydown', function(e){
      var j = e.key === 'ArrowRight' ? i + 1 : e.key === 'ArrowLeft' ? i - 1 : e.key === 'Home' ? 0 : e.key === 'End' ? TABS.length - 1 : null;
      if (j == null) return; e.preventDefault(); j = (j + TABS.length) % TABS.length; chonTab(TABS[j]); TABS[j].focus();
    });
  });

  /* ---------- trạng thái guacd ---------- */
  function trangThai(){
    return api('/remote-desktop/trang-thai').then(function(d){
      GUACD = !!d.guacd;
      var e = $('rd-tt'); e.className = 'rd-tt ' + (d.guacd ? 'ok' : d.dang_cai ? 'cho' : '');
      e.querySelector('span').textContent = d.guacd ? 'guacd sẵn sàng' : d.dang_cai ? 'Đang cài guacd...' : 'guacd chưa chạy';
      var lui = d.guacd_user_rieng === false && !d.dang_cai;              // R-2: guacd da lui ve uid 1000 -> canh bao + cho cai lai
      $('rd-canh').hidden = !lui;
      $('rd-cai').hidden = !lui && (!!d.guacd || !!d.dang_cai);
      if (d.dang_cai) setTimeout(trangThai, 3000);
      veDs();
    }).catch(function(){ GUACD = null; });
  }
  $('rd-cai').addEventListener('click', function(){
    if (!confirm('Cài Docker (nếu chưa có) và chạy guacd trên Console? Cần Internet, mất vài phút.')) return;
    api('/remote-desktop/cai', {}).then(function(){ setTimeout(trangThai, 800); });
  });

  /* ---------- danh sách ---------- */
  function taiLai(){
    trangThai();
    return api('/phien/api/ds?loai=rdp').then(function(d){
      DS = d.phien || [];
      NHOM = d.nhom || []; NHOM_DEM = d.nhom_dem || {}; veDs();
    }).catch(function(){ bao('Không tải được danh sách máy. Kiểm tra kết nối rồi tải lại trang.', 'err'); });
  }
  function veDs(){
    var goc = $('rd-ds'), q = ($('rd-loc').value || '').trim().toLowerCase();
    goc.textContent = '';
    if (!DS.length){
      goc.appendChild(h('div', {cls:'rd-rong'}, [icon('pc-to'), h('h3', {text:'Chưa có máy Remote Desktop nào'}),
        h('p', {text:'Thêm từng máy, hoặc nhập cả danh sách từ file CSV (xuất từ Excel hay từ một Console khác).'}),
        h('div', {cls:'bd'}, [nut('Máy mới', '', moiMay), nut('Nhập CSV', 'gray', moCsv)])]));
      $('rd-dem').textContent = ''; return;
    }
    var nhom = {}, thuTu = [];
    DS.forEach(function(p){ var g = p.nhom || ''; (nhom[g] = nhom[g] || []).push(p); });
    NHOM.forEach(function(g){ if (!nhom[g]) nhom[g] = []; });
    thuTu = Object.keys(nhom).filter(Boolean).sort(function(a, b){ return a.toLowerCase().localeCompare(b.toLowerCase(), 'vi'); });
    if (nhom['']) thuTu.push('');
    var dem = 0;
    thuTu.forEach(function(g){
      var cac = nhom[g].filter(function(p){
        return !q || [p.ten, p.host, p.user, p.domain, p.nhom, p.ghi_chu].join(' ').toLowerCase().indexOf(q) >= 0;
      }).sort(function(a, b){ return (a.ten || '').localeCompare(b.ten || '', 'vi'); });
      if (q && !cac.length) return;
      dem += cac.length;
      var ul = h('ul');
      cac.forEach(function(p){ ul.appendChild(dongMay(p)); });
      var det = h('details', {cls:'rd-nhom', open:true}, [
        h('summary', {}, [h('span', {text:g || 'Chưa xếp nhóm'}), h('span', {cls:'so', text:'(' + nhom[g].length + ')'})]),
        cac.length ? ul : h('p', {cls:'rd-trong-nhom', text:'Chưa có máy. Bấm "Máy mới" và chọn nhóm này.'})]);
      goc.appendChild(det);
    });
    if (q && !dem) goc.appendChild(h('p', {cls:'rd-rong', text:'Không có máy nào khớp "' + $('rd-loc').value.trim() + '".'}));
    $('rd-dem').textContent = q ? dem + ' / ' + DS.length + ' máy' : DS.length + ' máy';
  }
  function nut(t, cls, fn){ var b = h('button', {type:'button', cls:cls || null, text:t}); b.addEventListener('click', fn); return b; }
  function dongMay(p){
    var tat = GUACD === false;
    var mo = h('button', {type:'button', cls:'rd-mo', 'aria-disabled':tat ? 'true' : null,
      'aria-label':'Mở ' + (p.ten || p.host) + (p.co_mat_khau ? '' : ', sẽ hỏi mật khẩu') + ' (tab mới)',
      title:p.ghi_chu || null}, [
      h('span', {cls:'ic', 'aria-hidden':'true', text:'RDP'}),
      h('span', {cls:'chu'}, [h('b', {text:p.ten || p.host}), h('small', {}, [moTa(p), h('span', {cls:'mk-ngan', text:p.co_mat_khau ? ' · đã lưu MK' : ''})])]),
      h('span', {cls:'rd-mk' + (p.co_mat_khau ? ' co' : ''), 'aria-hidden':'true', text:p.co_mat_khau ? 'Đã lưu mật khẩu' : 'Hỏi mật khẩu'}),
      h('span', {cls:'di', 'aria-hidden':'true'}, [h('span', {text:'Mở'}), icon('go')])]);
    mo.addEventListener('click', function(){ moMay(p); });
    var sua = h('button', {type:'button', cls:'gray small rd-sua', text:'Sửa', 'aria-label':'Sửa ' + (p.ten || p.host)});
    sua.addEventListener('click', function(){ suaMay(p); });
    return h('li', {cls:'rd-muc'}, [mo, sua]);
  }
  $('rd-loc').addEventListener('input', veDs);

  /* ---------- mở 1 cú nhấp ----------
     window.open('about:blank') PHẢI gọi đồng bộ trong sự kiện bấm, trước fetch; gọi sau fetch sẽ bị chặn popup. */
  function kichThuoc(){ var sc = window.screen || {};
    return {w:Math.min(innerWidth, sc.availWidth || innerWidth), h:Math.min(innerHeight, sc.availHeight || innerHeight), dpi:Math.round(96 * (window.devicePixelRatio || 1))}; }
  function moCuaSo(){ return window.open('about:blank', '_blank'); }
  function goiMo(p, w, them){
    var du = Object.assign(kichThuoc(), them || {});
    return api('/remote-desktop/phien/' + encodeURIComponent(p.ma) + '/mo', du).then(function(k){
      if (!k.tok){ if (w) w.close(); return k.tb || k.loi || 'Không mở được.'; }
      var u = '/remote-desktop/xem?tok=' + encodeURIComponent(k.tok) + '&ten=' + encodeURIComponent(p.ten || p.host) +
        (k.tep ? '&tep=1' : (k.tep_ma ? '&tep=' + encodeURIComponent(k.tep_ma) : ''));   /* B6: '' = không quyền remote-file */
      if (w) w.location = u; else location.href = u;
      return '';
    }).catch(function(){ if (w) w.close(); return 'Không gọi được máy chủ.'; });
  }
  function moMay(p){
    if (GUACD === false){ bao('guacd chưa chạy nên chưa mở được máy. Bấm "Cài / bật guacd" ở trên.'); return; }
    if (!p.co_mat_khau){ hoiMk(p); return; }
    bao(''); var w = moCuaSo();
    goiMo(p, w).then(function(loi){ if (loi) bao(loi, 'err'); });
  }
  var HOI = null;
  function hoiMk(p){
    HOI = p; var f = $('rd-h');
    f.reset(); $('rd-h-loi').hidden = true;
    $('rd-hoi-tieude').textContent = 'Mở ' + (p.ten || p.host);
    $('rd-hoi-mota').textContent = moTa(p) + '. Máy này chưa lưu mật khẩu.';
    $('rd-h-nhan').textContent = 'Mật khẩu' + (p.user ? ' của ' + p.user : '');
    moPop($('rd-pop-hoi')); f.mk.focus();
  }
  $('rd-h').addEventListener('submit', function(e){
    e.preventDefault(); var f = e.target, mk = f.mk.value, luuMk = f.luu.checked, p = HOI;
    var w = moCuaSo();
    goiMo(p, w, {mk:mk}).then(function(loi){
      f.mk.value = '';
      if (loi){ mk = ''; $('rd-h-loi').textContent = loi; $('rd-h-loi').hidden = false; return; }
      $('rd-pop-hoi').close();
      if (!luuMk){ mk = ''; return; }
      /* /phien/api/luu thay CẢ bản ghi: gửi đủ trường cũ, chỉ thêm mật khẩu */
      var du = banGhi(p); du.mat_khau = mk; du.luu_mat_khau = 1; mk = '';
      api('/phien/api/luu', du).then(function(k){ if (!k.ok) bao('Đã mở máy nhưng chưa lưu được mật khẩu: ' + (k.loi || ''), 'err'); taiLai(); });
    });
  });

  /* ---------- thêm / sửa máy: mật khẩu 3 trạng thái ----------
     mới:            để trống = không lưu; nhập = lưu
     sửa, đã có MK:  để trống = GIỮ; nhập = THAY; tích "Xóa" = XÓA (ô nhập bị khóa và xóa trắng) */
  var f = $('rd-f');
  function dsNhom(chon){
    var s = f.nhom; s.textContent = '';
    s.appendChild(h('option', {value:'', text:'Chưa xếp nhóm'}));
    (chon && NHOM.indexOf(chon) < 0 ? NHOM.concat([chon]) : NHOM).forEach(function(g){ s.appendChild(h('option', {value:g, text:g})); });
    s.value = chon || '';
  }
  var GOC = null;
  function banGhi(p){ var d = {}; ['ma', 'ten', 'nhom', 'host', 'port', 'user', 'domain', 'security', 'ghi_chu'].forEach(function(k){ d[k] = p[k] == null ? '' : p[k]; }); d.loai = 'rdp'; return d; }
  function doiDich(){   /* máy chủ bỏ mật khẩu đã lưu khi đổi host/cổng/tài khoản/domain (tránh gửi mật khẩu tới máy khác) */
    if (!GOC || !GOC.co_mat_khau) return false;
    return f.host.value.trim().toLowerCase() !== String(GOC.host || '').toLowerCase() || String(+(f.port.value || 3389)) !== String(GOC.port || 3389) ||
      f.user.value.trim() !== String(GOC.user || '') || f.domain.value.trim() !== String(GOC.domain || '') ||
      ({rdp:0, any:1, tls:2, nla:3}[f.security.value] || 0) < ({rdp:0, any:1, tls:2, nla:3}[GOC.security || 'any'] || 0);   /* hạ mức bảo mật = mất MK (phien._doi_dich) */
  }
  function moForm(p){
    GOC = p || null;
    f.reset(); $('rd-f-loi').hidden = true; dsNhom(p && p.nhom);
    f.querySelectorAll('[aria-invalid]').forEach(function(x){ x.removeAttribute('aria-invalid'); });
    var co = !!(p && p.co_mat_khau);
    $('rd-may-tieude').textContent = p ? 'Sửa máy: ' + (p.ten || p.host) : 'Máy Remote Desktop mới';
    f.ma.value = p ? p.ma : '';
    ['ten', 'host', 'user', 'domain', 'ghi_chu'].forEach(function(k){ f[k].value = p ? (p[k] || '') : ''; });
    f.port.value = p ? (p.port || 3389) : 3389; f.security.value = p ? (p.security || 'any') : 'any';
    var tt = $('rd-f-mk-tt'); tt.className = 'rd-mk' + (co ? ' co' : ''); tt.textContent = co ? 'Đã lưu mật khẩu' : 'Chưa lưu mật khẩu';
    $('rd-f-mk-tt').parentNode.hidden = !p;
    $('rd-f-mk-nhan').textContent = co ? 'Mật khẩu mới' : 'Mật khẩu (tùy chọn)';
    $('rd-f-xoa-dong').hidden = !co; f.mk.disabled = false;
    goiY();
    $('rd-f-xoa-may').hidden = !p;
    moPop($('rd-pop-may')); (p ? f.ten : f.host).focus();
  }
  function goiY(){
    var co = !$('rd-f-xoa-dong').hidden, g = $('rd-f-mk-gy');
    g.classList.remove('canh');
    $('rd-f-dich-gy').hidden = !(doiDich() && !f.xoa_mk.checked && !f.mk.value);
    if (f.xoa_mk.checked) g.textContent = 'Mật khẩu đã lưu sẽ bị xóa khi bấm Lưu. Lần mở sau Console sẽ hỏi.';
    else if (co && !f.mk.value && doiDich()){ g.textContent = 'Bạn đã đổi địa chỉ, cổng, tài khoản, domain hoặc hạ mức bảo mật: mật khẩu đã lưu sẽ bị bỏ. Nhập lại mật khẩu nếu muốn lưu.'; g.classList.add('canh'); }
    else if (co) g.textContent = f.mk.value ? 'Mật khẩu đã lưu sẽ được thay bằng mật khẩu vừa nhập.' : 'Để trống = giữ mật khẩu đã lưu. Nhập = thay mật khẩu mới.';
    else g.textContent = f.mk.value ? 'Mật khẩu sẽ được lưu mã hóa, không hiện lại.' : 'Để trống thì mỗi lần mở Console sẽ hỏi. Nhập thì lưu mã hóa, không hiện lại.';
  }
  ['mk', 'host', 'port', 'user', 'domain'].forEach(function(k){ f[k].addEventListener('input', goiY); });
  f.security.addEventListener('change', goiY);
  f.xoa_mk.addEventListener('change', function(){
    f.mk.disabled = f.xoa_mk.checked; if (f.xoa_mk.checked) f.mk.value = ''; goiY();
  });
  function moiMay(){ moForm(null); }
  function suaMay(p){ moForm(p); }
  $('rd-moi').addEventListener('click', moiMay);
  function loiForm(t, o){
    var e = $('rd-f-loi'); e.textContent = t; e.hidden = false;
    f.querySelectorAll('[aria-invalid]').forEach(function(x){ x.removeAttribute('aria-invalid'); });
    if (o){ o.setAttribute('aria-invalid', 'true'); o.setAttribute('aria-errormessage', 'rd-f-loi'); o.focus(); }
  }
  f.addEventListener('submit', function(e){
    e.preventDefault();
    var nut = e.submitter ? e.submitter.value : 'luu', host = f.host.value.trim(), port = f.port.value.trim() || '3389';
    if (!host) return loiForm('Nhập địa chỉ IP hoặc tên máy.', f.host);
    if (!/^[A-Za-z0-9][A-Za-z0-9._:\-\[\]]{0,252}$/.test(host)) return loiForm('Địa chỉ máy chỉ gồm chữ, số và . - _ :', f.host);
    if (!/^\d{1,5}$/.test(port) || +port < 1 || +port > 65535) return loiForm('Cổng phải là số từ 1 đến 65535.', f.port);
    var du = {ma:f.ma.value || undefined, loai:'rdp', ten:f.ten.value.trim(), nhom:f.nhom.value, host:host, port:+port,
      user:f.user.value.trim(), domain:f.domain.value.trim(), security:f.security.value, ghi_chu:f.ghi_chu.value.trim()};
    if (f.xoa_mk.checked) du.xoa_mat_khau = 1;
    else if (f.mk.value){ du.mat_khau = f.mk.value; du.luu_mat_khau = 1; }   /* trống = giữ: KHÔNG gửi mat_khau */
    var w = nut === 'luu-mo' ? moCuaSo() : null;
    api('/phien/api/luu', du).then(function(k){
      f.mk.value = '';
      if (!k.ok){ if (w) w.close(); return loiForm(k.loi || 'Không lưu được.'); }
      $('rd-pop-may').close();
      taiLai().then(function(){
        var p = DS.filter(function(x){ return x.ma === k.ma; })[0];
        if (!w || !p) return;
        if (!p.co_mat_khau){ w.close(); hoiMk(p); return; }
        goiMo(p, w).then(function(loi){ if (loi) bao(loi, 'err'); });
      });
    }).catch(function(){ if (w) w.close(); loiForm('Không gọi được máy chủ.'); });
  });

  /* ---------- xóa máy ---------- */
  $('rd-f-xoa-may').addEventListener('click', function(){
    var ten = f.ten.value.trim() || f.host.value.trim();
    $('rd-xoa-mota').textContent = 'Xóa "' + ten + '" khỏi danh sách của bạn, kèm mật khẩu đã lưu (nếu có). Máy Windows không bị ảnh hưởng.';
    moPop($('rd-pop-xoa')); $('rd-xoa-huy').focus();
  });
  $('rd-xoa-ok').addEventListener('click', function(){
    api('/phien/api/xoa', {ma:f.ma.value}).then(function(k){
      $('rd-pop-xoa').close();
      if (k.ok === false){ loiForm(k.loi || 'Không xóa được.'); return; }
      $('rd-pop-may').close(); taiLai();
    });
  });

  /* ---------- nhóm máy Remote Desktop: hộp và danh sách riêng của tab này ---------- */
  function loiNhom(t){ var e = $('rd-nh-loi'); e.textContent = t || ''; e.hidden = !t; }
  function veHopNhom(){
    var goc = $('rd-nh-ds'); goc.textContent = '';
    if (!NHOM.length) goc.appendChild(h('p', {cls:'hint', text:'Chưa có nhóm nào. Thêm nhóm đầu tiên ở bên dưới.'}));
    NHOM.forEach(function(g){
      goc.appendChild(h('div', {cls:'nh-hang'}, [h('b', {text:g, title:g, style:'white-space:normal;overflow-wrap:anywhere'}), h('small', {text:(NHOM_DEM[g] || 0) + ' máy'}),
        h('button', {type:'button', cls:'gray', 'data-doi':g, text:'Đổi tên'}),
        h('button', {type:'button', cls:'red', 'data-xoa-nhom':g, text:'Xóa'})]));
    });
  }
  function goiNhom(viec, du, xong){
    du.loai = 'rdp';
    api('/phien/api/nhom/' + viec, du).then(function(k){
      if (!k.ok) return loiNhom(k.loi || 'Không làm được.');
      loiNhom(''); if (xong) xong();
      taiLai().then(veHopNhom);
    }).catch(function(){ loiNhom('Không gọi được máy chủ.'); });
  }
  function themNhom(){ goiNhom('tao', {ten:$('rd-nh-ten').value}, function(){ $('rd-nh-ten').value = ''; }); }
  $('rd-nhom').addEventListener('click', function(){
    loiNhom(''); veHopNhom(); moPop($('rd-pop-nhom')); $('rd-nh-ten').focus();
    taiLai().then(veHopNhom);
  });
  $('rd-nh-them').addEventListener('click', themNhom);
  $('rd-nh-ten').addEventListener('keydown', function(e){ if (e.key === 'Enter'){ e.preventDefault(); themNhom(); } });
  $('rd-nh-ds').addEventListener('click', function(e){
    var dn = e.target.closest('[data-doi]'), xn = e.target.closest('[data-xoa-nhom]');
    if (dn){
      var cu = dn.getAttribute('data-doi'), moi = prompt('Tên mới cho nhóm "' + cu + '":', cu);
      if (moi !== null) goiNhom('doi-ten', {cu:cu, moi:moi});
    }
    if (xn){
      var g = xn.getAttribute('data-xoa-nhom'), n = NHOM_DEM[g] || 0;
      XOA_NHOM = g;
      $('rd-xnh-mota').textContent = 'Xóa nhóm "' + g + '"?' + (n ? ' ' + n + ' máy trong nhóm sẽ thành chưa xếp nhóm (không bị xóa).' : '');
      moPop($('rd-pop-xoa-nhom')); $('rd-xnh-huy').focus();
    }
  });
  var XOA_NHOM = '';
  $('rd-xnh-ok').addEventListener('click', function(){ $('rd-pop-xoa-nhom').close(); goiNhom('xoa', {ten:XOA_NHOM}); });

  /* ---------- nhập CSV: chọn file -> xem trước từng dòng -> nhập ----------
     Bản xem trước KHÔNG có mật khẩu (chỉ co_mat_khau). Bấm "Nhập" gửi lại CHÍNH file đó kèm lựa chọn dòng trùng,
     máy chủ kiểm lại từ đầu; không giữ file tạm giữa hai bước. */
  function buoc(n){ [1, 2, 3].forEach(function(i){ $('rd-csv-b' + i).hidden = i !== n; });
    $('rd-csv-ok').hidden = n !== 2; $('rd-csv-lai').hidden = n !== 2; $('rd-csv-dong').textContent = n === 3 ? 'Đóng' : 'Hủy'; }
  function loiCsv(t){ var e = $('rd-csv-loi'); e.textContent = t || ''; e.hidden = !t; }
  var BEN = 'rdp';   /* hop nhap CSV dung chung cho hai tab; may chu chi nhan may cua ben dang mo */
  function moCsvBen(ben){ BEN = ben; $('rd-csv-loai').textContent = ben === 'rdp' ? 'rdp (để trống cũng là rdp)' : 'ssh hoặc telnet (để trống = ssh)';
    $('rd-csv-tieude').textContent = ben === 'rdp' ? 'Nhập máy Remote Desktop từ CSV' : 'Nhập máy SSH, Telnet từ CSV'; moHopCsv(); }
  function moCsv(){ moCsvBen('rdp'); }
  function moHopCsv(){ FILE = null; KQ = null; $('rd-csv-file').value = ''; loiCsv(''); buoc(1); moPop($('rd-pop-csv')); $('rd-csv-file').focus(); }
  $('rd-nhap').addEventListener('click', moCsv);
  $('nut-csv').addEventListener('click', function(){ moCsvBen('ssh'); });
  $('rd-csv-lai').addEventListener('click', moHopCsv);
  $('rd-pop-csv').addEventListener('close', function(){ FILE = null; KQ = null; $('rd-csv-file').value = ''; $('rd-csv-tb').textContent = ''; });
  $('rd-csv-mau').addEventListener('click', function(e){
    e.preventDefault();
    var a = h('a', {href:URL.createObjectURL(new Blob(['﻿ten,nhom,loai,host,port,user,domain,security,ghi_chu,mat_khau\r\n'], {type:'text/csv'})), download:BEN === 'rdp' ? 'mau-remote-desktop.csv' : 'mau-terminal.csv'});
    document.body.appendChild(a); a.click(); a.remove();
  });
  function chonFile(file){
    loiCsv('');
    if (!file) return;
    if (!/\.csv$/i.test(file.name)) return loiCsv('Chỉ nhận file .csv.');
    if (file.size > 1048576) return loiCsv('File lớn hơn 1 MB. Chia nhỏ file rồi nhập từng phần.');
    FILE = file;
    var fd = new FormData(); fd.append('tep', file); fd.append('loai', BEN); fd.append('che_do', 'xem'); fd.append('trung', giaTriTrung());
    $('rd-csv-ten').textContent = 'Đang kiểm ' + file.name + '...';
    guiForm('/phien/api/csv/nhap', fd).then(function(k){
      if (!k.ok){ FILE = null; return loiCsv(k.loi || 'Không đọc được file.'); }
      KQ = k; KQ.ten_file = file.name; LOC = 'tat_ca'; veXemTruoc(); buoc(2); $('rd-csv-loc').querySelector('button').focus();
    }).catch(function(){ loiCsv('Không gọi được máy chủ.'); });
  }
  $('rd-csv-file').addEventListener('change', function(e){ chonFile(e.target.files[0]); });
  var tha = $('rd-tha');
  ['dragenter', 'dragover'].forEach(function(ev){ tha.addEventListener(ev, function(e){ e.preventDefault(); tha.classList.add('vao'); }); });
  ['dragleave', 'drop'].forEach(function(ev){ tha.addEventListener(ev, function(e){ e.preventDefault(); tha.classList.remove('vao'); }); });
  tha.addEventListener('drop', function(e){ chonFile(e.dataTransfer.files[0]); });
  /* thả lệch ra ngoài vùng thả: không để trình duyệt mở file CSV ngay trong tab */
  ['dragover', 'drop'].forEach(function(ev){ $('rd-pop-csv').addEventListener(ev, function(e){ e.preventDefault(); }); });

  var NHAN_TT = {hop_le:'Hợp lệ', loi:'Lỗi', trung:'Trùng'}, NHAN_LOAI = {rdp:'RDP', ssh:'SSH', telnet:'Telnet'};
  function giaTriTrung(){ return document.querySelector('input[name=trung]:checked').value; }
  function xuLy(d){   /* nhãn theo lựa chọn hiện tại (máy chủ tính lại khi Nhập) */
    if (d.trang_thai === 'loi') return d.loi || '';
    if (d.trang_thai === 'trung') return giaTriTrung() === 'ghi_de' ? 'Sẽ ghi đè máy đã lưu' : 'Bỏ qua, giữ máy đã lưu';
    return 'Thêm mới';
  }
  function veXemTruoc(){
    var t = KQ.dem || {}, loc = $('rd-csv-loc');
    $('rd-csv-ten').textContent = (KQ.ten_file || 'File') + ': ' + KQ.dong.length + ' dòng. Kiểm từng dòng trước khi nhập, chưa ghi gì vào danh sách.';
    loc.textContent = '';
    [['tat_ca', 'Tất cả', KQ.dong.length], ['hop_le', 'Hợp lệ', t.hop_le || 0], ['trung', 'Trùng', t.trung || 0], ['loi', 'Lỗi', t.loi || 0]].forEach(function(x){
      var b = h('button', {type:'button', 'aria-pressed':LOC === x[0] ? 'true' : 'false', text:x[1] + ' ' + x[2]});
      b.addEventListener('click', function(){ LOC = x[0]; veXemTruoc(); loc.querySelectorAll('button')[['tat_ca', 'hop_le', 'trung', 'loi'].indexOf(x[0])].focus(); });
      loc.appendChild(b);
    });
    var tb = $('rd-csv-tb'); tb.textContent = '';
    KQ.dong.filter(function(d){ return LOC === 'tat_ca' || d.trang_thai === LOC; }).forEach(function(d){
      tb.appendChild(h('tr', {}, [
        h('td', {cls:'so', 'data-nhan':'Dòng', text:String(d.dong)}),
        h('td', {cls:'kq'}, [h('span', {cls:'rd-tt-dong ' + d.trang_thai}, [h('i', {'aria-hidden':'true'}), NHAN_TT[d.trang_thai] || d.trang_thai])]),
        h('td', {cls:'ten', 'data-nhan':'Tên', text:d.ten || ''}),
        h('td', {cls:'may', 'data-nhan':'Máy', text:(d.user ? d.user + '@' : '') + (d.host || '')}),
        h('td', {cls:'nh', 'data-nhan':'Loại', text:NHAN_LOAI[d.loai] || d.loai || ''}),
        h('td', {cls:'mk', 'data-nhan':'Mật khẩu', text:d.co_mat_khau ? 'Có' : 'Không'}),
        h('td', {cls:'ly', 'data-nhan':'Xử lý', text:xuLy(d)})]));
    });
    $('rd-csv-trung').hidden = !t.trung;
    $('rd-csv-nhac2').textContent = KQ.nhac || ''; $('rd-csv-nhac2').hidden = !KQ.nhac;
    var se = (t.hop_le || 0) + (t.trung || 0);
    var ok = $('rd-csv-ok'); ok.disabled = !se; doiNutNhap();
  }
  function doiNutNhap(){
    if (!KQ) return; var t = KQ.dem || {}, gd = giaTriTrung() === 'ghi_de';
    var n = (t.hop_le || 0) + (gd ? (t.trung || 0) : 0);
    $('rd-csv-ok').textContent = n ? 'Nhập ' + n + ' máy' : 'Không có dòng nào để nhập'; $('rd-csv-ok').disabled = !n;
  }
  document.querySelectorAll('input[name=trung]').forEach(function(r){ r.addEventListener('change', function(){ if (KQ) veXemTruoc(); }); });
  $('rd-csv-ok').addEventListener('click', function(){
    if (!FILE) return;
    var fd = new FormData(); fd.append('tep', FILE); fd.append('loai', BEN); fd.append('che_do', 'ghi'); fd.append('trung', giaTriTrung());
    var b = this; b.disabled = true; b.textContent = 'Đang nhập...';
    guiForm('/phien/api/csv/nhap', fd).then(function(k){
      if (!k.ok){ b.disabled = false; doiNutNhap(); return loiCsv(k.loi || 'Không nhập được.'); }
      var dem = k.dem || {}, gd = 0, bq = 0;
      (k.dong || []).forEach(function(d){ if (d.xu_ly === 'ghi đè') gd++; else if (d.xu_ly === 'bỏ qua' || d.trang_thai === 'loi') bq++; });
      var them = (k.so_da_ghi || 0) - gd, co_mk = !!k.nhac;
      $('rd-csv-kq').textContent = 'Đã lưu ' + (k.so_da_ghi || 0) + ' máy: thêm mới ' + them + (gd ? ', ghi đè ' + gd : '') +
        (bq ? '. Bỏ qua ' + bq + ' dòng (' + (dem.loi || 0) + ' lỗi, ' + (bq - (dem.loi || 0)) + ' trùng)' : '') + '.';
      if (k.nhac) $('rd-csv-nhac').textContent = k.nhac;
      $('rd-csv-nhac').hidden = !co_mk;
      FILE = null; $('rd-csv-file').value = ''; buoc(3); $('rd-csv-dong').focus(); if (BEN === 'rdp') taiLai(); else window.CSPhienTaiLai();
    }).catch(function(){ b.disabled = false; doiNutNhap(); loiCsv('Không gọi được máy chủ.'); });
  });

  /* ---------- đóng popup bằng nút [data-dong] (Esc do <dialog> tự xử lý) ---------- */
  document.querySelectorAll('dialog.rd-pop [data-dong]').forEach(function(b){
    b.addEventListener('click', function(){ b.closest('dialog').close(); });
  });

  if (location.hash === '#rdp' || new URLSearchParams(location.search).get('tab') === 'rdp') chonTab($('pt-t-rdp'), false);
  window.addEventListener('hashchange', function(){ if (location.hash === '#rdp') chonTab($('pt-t-rdp'), false); });
})();
