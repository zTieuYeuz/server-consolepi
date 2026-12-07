/* 2.0.11 B6 — Truyền file trên trang xem Remote Desktop (/remote-desktop/xem).
   Lên: Guacamole client.createFileStream + BlobWriter (tiến trình theo ack). Về: client.onfile + đọc từng khúc, ack từng blob (01/12: ghi đĩa khi có File System Access API, còn lại giới hạn RAM).
   Gọi: CSRdpTep.gan(client, {ten:'<tên máy>', tep:'1'|'cai'|'day'|'loi'|''}). '' = không có quyền remote-file: không hiện gì.
   Dữ liệu ngoài (tên file, thông báo guacd) chỉ đi qua textContent. Máy chủ vẫn là nơi chặn thật (ack 768/771/513). */
(function(){
  'use strict';
  var MA_LOI = {
    513: 'Console sắp đầy đĩa (còn dưới 10% trống): không nhận thêm file.',
    768: 'Tên file bị chặn: không được chứa / \\ : hoặc ký tự điều khiển. Đổi tên rồi gửi lại.',
    771: 'Tài khoản của bạn không có quyền truyền file.'
  };
  var LY_TAT = {
    cai: 'Truyền file chưa bật trên Console này. Quản trị viên vào trang Remote Desktop, bấm "Cài / bật guacd" một lần nữa để gắn ổ đĩa tạm, rồi mở lại phiên.',
    day: 'Console sắp đầy đĩa nên phiên này mở không kèm truyền file. Dọn bớt dung lượng trên Console rồi mở lại phiên.',
    loi: 'Console không chuẩn bị được ổ đĩa tạm cho phiên này. Mở lại phiên; nếu vẫn lỗi, báo quản trị viên.'
  };
  var C = null, O = {}, DS = [], DEM_DANG = 0, KHO = null, NGAN = ['/'], HEN_LK = null, HEN_LAY = null, GIU = null, $ = function(i){ return document.getElementById(i); };

  function h(tag, a, con){
    var e = document.createElement(tag);
    Object.keys(a || {}).forEach(function(k){ var v = a[k]; if (v == null || v === false) return;
      if (k === 'text') e.textContent = v; else if (k === 'cls') e.className = v; else e.setAttribute(k, v === true ? '' : v); });
    (con || []).forEach(function(x){ if (x != null) e.appendChild(typeof x === 'string' ? document.createTextNode(x) : x); });
    return e;
  }
  function co(n){ if (n == null) return ''; var u = ['B', 'KB', 'MB', 'GB', 'TB'], i = 0; while (n >= 1024 && i < 4){ n /= 1024; i++; }
    return (i ? n.toFixed(n < 10 ? 1 : 0).replace('.', ',') : String(n)) + ' ' + u[i]; }
  function tenHopLe(t){ return !!t && t.length <= 255 && t !== '.' && t !== '..' && !/[\/\\:\u0000-\u001f\u007f]/.test(t) && !CF.test(t) && !/\p{Cf}/u.test(t); }
  /* Ky tu dinh dang Unicode (Cf: U+200B-U+200F dao chieu/zero-width, U+202A-U+202E, U+2060-U+206F, U+FEFF, U+061C, U+00AD) - gia duoi file ("<U+202E>gpj.exe" hien "exe.jpg"). */
  var CF = /[\u00ad\u061c\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\ufff9-\ufffb]/;
  var CF_G = new RegExp(CF.source, 'g');
  /* Ten file tu may remote (chieu ve): hien va luu bang ten DA LOC (L-C). May chu cung loc truoc khi gui ve. */
  function tenAnToan(t){ t = String(t || '').replace(CF_G, '_').replace(/[\/\\:\u0000-\u001f\u007f]/g, '_').trim().slice(0, 200);
    return (!t || t === '.' || t === '..') ? 'file' : t; }
  var GIOI_HAN_RAM = window.CS_TEP_GIOI_HAN_RAM || 500 * 1024 * 1024;    /* tai ve khi trinh duyet khong ghi thang ra dia duoc (L-E: 1 GB lam Chromium phinh ~3,4 GB) */
  var GHI_DIA = typeof window.showSaveFilePicker === 'function' && window.isSecureContext;
  function noi(t){ var n = $('tep-noi'); n.textContent = ''; setTimeout(function(){ n.textContent = t; }, 30); }   /* đọc cho trình đọc màn hình */

  /* ---------- dựng giao diện ---------- */
  function dung(){
    var thanh = $('thanh');
    var nut = h('button', {type:'button', id:'b-tep', 'aria-haspopup':'true', 'aria-controls':'tep-khung', 'aria-expanded':'false'}, ['Truyền file']);
    thanh.insertBefore(nut, $('b-full'));
    nut.addEventListener('click', function(){ moKhung(true); });
    var chon = h('input', {type:'file', id:'tep-chon', multiple:true, hidden:true, tabindex:'-1', 'aria-hidden':'true'});
    chon.addEventListener('change', function(){ guiNhieu(chon.files); chon.value = ''; });
    var ds = h('ul', {id:'tep-ds', cls:'tep-ds', 'aria-label':'File đang và đã gửi'});
    var khung = h('section', {id:'tep-khung', hidden:true, 'aria-labelledby':'tep-tieude'}, [
      h('header', {}, [h('h2', {id:'tep-tieude', text:'Truyền file'}), h('span', {id:'tep-dem', 'aria-hidden':'true'}),
        h('button', {type:'button', id:'tep-an', 'aria-label':'Ẩn bảng truyền file', text:'✕'})]),
      O.tep === '1'
        ? h('details', {id:'tep-hd', open:window.matchMedia('(min-width:601px) and (min-height:501px)').matches}, [h('summary', {text:'Cách dùng'}), h('ol', {}, [
            h('li', {}, ['Gửi: bấm ', h('b', {text:'Chọn file để gửi'}), ' hoặc kéo thả file vào cửa sổ này. File vào ổ ', h('b', {text:'Console'}), ' trong This PC của máy remote.']),
            h('li', {}, ['Lấy: trên máy remote chép file vào ổ ', h('b', {text:'Console'}), ', rồi bấm ', h('b', {text:'Làm mới'}), ' và ', h('b', {text:'Lấy'}), '. Chép vào ', h('code', {text:'Console\\Download'}), ' thì file tự về.']),
            h('li', {text:'Cột bên phải chỉ thấy ổ Console, không thấy các ổ khác của máy remote.'}),
            h('li', {text:'Ngắt kết nối là ổ Console bị xóa sạch. Chép file ra Desktop trên máy remote trước khi ngắt.'}),
            h('li', {text: GHI_DIA ? 'File lấy về: trình duyệt hỏi nơi lưu rồi ghi thẳng ra đĩa, không giới hạn cỡ.'
              : 'Mỗi file lấy về tối đa ' + co(GIOI_HAN_RAM) + ' (trình duyệt giữ file trong bộ nhớ tới khi bạn bấm Lưu). File lớn hơn: nén hoặc chia nhỏ trên máy remote trước khi chép. Mở Console bằng địa chỉ https:// trên Chrome hoặc Edge thì không giới hạn (trình duyệt ghi thẳng ra đĩa).'})])])
        : h('div', {cls:'tep-tat', role:'note'}, [h('b', {text:'Truyền file đang tắt. '}), LY_TAT[O.tep] || LY_TAT.loi]),
      O.tep === '1' ? h('div', {cls:'tep-cot2'}, [
        h('div', {cls:'tep-cot', id:'tep-cot-len', role:'group', 'aria-labelledby':'tep-h-len'}, [
          h('div', {cls:'tep-dau'}, [h('h3', {id:'tep-h-len', text:'Gửi file'}), h('button', {type:'button', id:'tep-them', text:'Chọn file để gửi'})]),
          h('p', {cls:'tep-gy', text:'Từ máy bạn vào ổ Console. Có thể kéo thả vào cửa sổ.'}), ds]),
        h('div', {cls:'tep-cot', id:'tep-cot-ve', role:'group', 'aria-labelledby':'tep-h-ve'}, [
          h('div', {cls:'tep-dau'}, [h('h3', {id:'tep-h-ve', text:'Lấy file (ổ Console)'}), h('button', {type:'button', id:'tep-lai', text:'Làm mới'})]),
          h('div', {cls:'tep-dau'}, [h('button', {type:'button', id:'tep-len-tren', disabled:true, text:'↑ Lên'}), h('span', {id:'tep-duong', text:'Console\\'})]),
          h('ul', {id:'tep-ds-ve', cls:'tep-ds', 'aria-label':'File đang và đã lấy về'}),
          h('p', {cls:'tep-gy', id:'tep-o-tt', role:'status', text:'Đang chờ ổ Console...'}),
          h('ul', {id:'tep-o', 'aria-label':'File trong ổ Console'})])]) : ds]);
    var tha = h('div', {id:'tep-tha', hidden:true, 'aria-hidden':'true'}, [h('div', {}, [h('b', {text:'Thả file để gửi'}),
      h('span', {text:'vào ổ "Console" trên máy ' + (O.ten || '')})])]);
    var noiDoc = h('div', {id:'tep-noi', cls:'tep-an', 'aria-live':'polite', role:'status'});
    [chon, khung, tha, noiDoc].forEach(function(e){ document.body.appendChild(e); });
    $('tep-an').addEventListener('click', function(){ moKhung(false); nut.focus(); });
    if ($('tep-them')){
      $('tep-them').addEventListener('click', function(){ chon.click(); });
      $('tep-lai').addEventListener('click', lietKe);
      $('tep-len-tren').addEventListener('click', function(){ if (NGAN.length > 1){ NGAN.pop(); lietKe(); } });
    }
    khung.addEventListener('keydown', function(e){ if (e.key === 'Escape'){ moKhung(false); nut.focus(); } });
    if (O.tep === '1') keoTha(tha);
  }
  function moKhung(mo, khongFocus){
    var vuaMo = mo && $('tep-khung').hidden;
    $('tep-khung').hidden = !mo; $('b-tep').setAttribute('aria-expanded', mo ? 'true' : 'false');
    $('thanh').classList.toggle('giu', mo);    /* thanh công cụ không trượt lên khi bảng đang mở */
    if (mo && !khongFocus && !$('tep-khung').contains(document.activeElement)) $('tep-an').focus();
    if (vuaMo) lietKe();      /* mỗi lần mở bảng đọc lại ổ Console */
  }
  function boNut(noiChua){ if (noiChua.contains(document.activeElement)) $('tep-an').focus(); noiChua.textContent = ''; }
  function demLai(){
    var dang = DS.filter(function(x){ return x.dang; }).length; DEM_DANG = dang;
    $('tep-dem').textContent = dang ? dang + ' đang truyền' : '';
    $('b-tep').textContent = dang ? 'Truyền file (' + dang + ')' : 'Truyền file';
  }

  /* ---------- một dòng trong bảng ---------- */
  function dong(huong, ten, tong){
    var thanh = h('div', {cls:'tep-thanh', role:'progressbar', 'aria-valuemin':'0', 'aria-valuemax':'100',
      'aria-label':(huong === 'len' ? 'Gửi ' : 'Nhận ') + ten}, [h('i')]);
    var tt = h('span', {cls:'tep-tt'}), nut = h('span', {cls:'tep-nut'});
    var li = h('li', {cls:'tep-muc ' + huong}, [
      h('span', {cls:'tep-ic', 'aria-hidden':'true', text:huong === 'len' ? '↑' : '↓'}),
      h('div', {cls:'tep-than'}, [h('b', {title:ten, text:ten}), thanh, h('div', {cls:'tep-duoi'}, [tt, nut])])]);
    var noiDat = (huong === 've' && $('tep-ds-ve')) || $('tep-ds');
    noiDat.insertBefore(li, noiDat.firstChild);
    var x = {li:li, thanh:thanh, tt:tt, nut:nut, ten:ten, tong:tong, dang:true, huong:huong};
    if (DS.length === 0 && $('tep-hd')) $('tep-hd').open = false;   /* 01/12: có file đầu tiên thì thu gọn Cách dùng, để dòng file không bị đẩy khuất (màn hẹp) */
    DS.push(x); demLai(); moKhung(true, huong === 've');    /* file VE tu may remote: mo bang nhung KHONG lay focus (Thap 2: nguoi dang go mat phim) */
    return x;
  }
  function tienDo(x, da){
    if (x.tong){ var p = Math.min(100, Math.round(da * 100 / x.tong)); x.thanh.firstChild.style.width = p + '%'; x.thanh.setAttribute('aria-valuenow', String(p));
      x.tt.textContent = (x.huong === 'len' ? 'Đang gửi ' : 'Đang nhận ') + p + '% · ' + co(da) + ' / ' + co(x.tong); }
    else { x.thanh.classList.add('vo-dinh'); x.thanh.removeAttribute('aria-valuenow');
      x.tt.textContent = 'Đang nhận · ' + co(da) + (GHI_DIA ? '' : ' (tối đa ' + co(GIOI_HAN_RAM) + ')'); }   /* 01/12: người dùng LAN thấy giới hạn ngay khi nhận, không đợi tới lúc vượt */
  }
  function xong(x, loai, chu){
    x.dang = false; x.li.classList.add(loai); x.tt.textContent = chu; x.thanh.classList.remove('vo-dinh');
    if (loai === 'ok'){ x.thanh.firstChild.style.width = '100%'; x.thanh.setAttribute('aria-valuenow', '100'); }
    if (loai === 'loi') x.tt.setAttribute('role', 'alert'); else x.tt.removeAttribute('role');
    demLai();
  }

  /* ---------- gửi lên ---------- */
  function guiNhieu(files){ Array.prototype.forEach.call(files || [], gui); }
  function gui(f){
    var x = dong('len', f.name, f.size);
    if (NGAT){ xong(x, 'loi', 'Không gửi: phiên đã ngắt. Mở lại phiên để gửi file.'); return; }
    if (!tenHopLe(f.name)){ xong(x, 'loi', 'Không gửi: ' + MA_LOI[768]); noi('Không gửi ' + f.name + ': tên file bị chặn.'); return; }
    tienDo(x, 0);
    var st = C.createFileStream(f.type || 'application/octet-stream', f.name), w = new Guacamole.BlobWriter(st), batDau = false;
    w.onack = function(s){
      if (!x.dang) return;
      if (s.isError()){ var m = MA_LOI[s.code] || ('guacd từ chối (' + s.code + '): ' + (s.message || '')); xong(x, 'loi', 'Lỗi: ' + m); noi('Gửi ' + f.name + ' lỗi: ' + m); return; }
      if (!batDau){ batDau = true; w.sendBlob(f); }
    };
    w.onprogress = function(b, da){ if (x.dang) tienDo(x, da); };
    w.oncomplete = function(){ w.sendEnd(); xong(x, 'ok', 'Đã gửi vào ổ Console · ' + co(f.size)); noi('Đã gửi ' + f.name); setTimeout(lietKe, 600); };
    w.onerror = function(){ xong(x, 'loi', 'Lỗi: trình duyệt không đọc được file này.'); };
  }

  /* ---------- nhận về (máy remote chép vào Console\Download) ----------
     guacd 1.5.5 chi day blob sau ack MO DAU va cho ack tung blob (thu that). Hai cach:
     (a) trinh duyet ghi thang ra dia (File System Access API, can HTTPS/localhost): hoi noi luu truoc, ack sau moi lan ghi xong -> khong giu file trong RAM;
     (b) con lai: giu tung khuc trong bo nho, toi da GIOI_HAN_RAM; vuot thi dung luong (ack loi) va bao ro. */
  function b64(d){ var s = atob(d), n = s.length, u = new Uint8Array(n); for (var i = 0; i < n; i++) u[i] = s.charCodeAt(i); return u; }
  function nhan(stream, mime, tenGoc){
    if (O.tep !== '1'){ stream.sendAck('Không bật truyền file', 0x0303); return; }
    var ten = tenAnToan(tenGoc), x = dong('ve', ten, null);
    if (GHI_DIA) nhanGhiDia(stream, x, ten); else nhanBoNho(stream, mime, x, ten);
  }
  function nhanGhiDia(stream, x, ten){
    x.tt.textContent = 'Có file từ máy remote. Chọn nơi lưu để bắt đầu nhận.';
    var luu = h('button', {type:'button', cls:'tep-luu', text:'Lưu về máy…'}), bo = h('button', {type:'button', cls:'tep-bo', text:'Bỏ qua'});
    x.nut.appendChild(luu); x.nut.appendChild(bo);
    noi('Có file ' + ten + ' từ máy remote. Bấm Lưu về máy để chọn nơi lưu.');
    bo.addEventListener('click', function(){ boNut(x.nut); stream.sendAck('Người dùng bỏ qua', 0x0300); xong(x, 'loi', 'Đã bỏ qua, không lưu.'); });
    luu.addEventListener('click', function(){
      window.showSaveFilePicker({suggestedName: ten}).then(function(fh){ return fh.createWritable(); }).then(function(w){
        boNut(x.nut); var da = 0, hang = Promise.resolve();
        tienDo(x, 0);
        stream.onblob = function(d){ var u = b64(d); hang = hang.then(function(){ return w.write(u); }).then(function(){ da += u.length; tienDo(x, da); stream.sendAck('OK', 0x0000); },
          function(){ stream.sendAck('Không ghi được ra đĩa', 0x0300); xong(x, 'loi', 'Lỗi: không ghi được ra đĩa.'); }); };
        stream.onend = function(){ hang.then(function(){ return w.close(); }).then(function(){ xong(x, 'ok', 'Đã lưu về máy · ' + co(da)); noi('Đã lưu ' + ten); }); };
        stream.sendAck('OK', 0x0000);   /* ack MO DAU sau khi da co noi ghi */
      }, function(){ x.tt.textContent = 'Chưa chọn nơi lưu. Bấm Lưu về máy để thử lại, hoặc Bỏ qua.'; });
    });
  }
  function nhanBoNho(stream, mime, x, ten){
    var khuc = [], da = 0, dung = false;
    tienDo(x, 0);
    stream.onblob = function(d){
      if (dung) return;
      var u = b64(d); da += u.length;
      if (da > GIOI_HAN_RAM){
        dung = true; khuc = []; stream.sendAck('File quá lớn cho trình duyệt này', 0x0300);
        xong(x, 'loi', 'Dừng nhận: file lớn hơn ' + co(GIOI_HAN_RAM) + ' (trình duyệt này phải giữ cả file trong bộ nhớ). Nén hoặc chia nhỏ file trên máy remote rồi chép lại vào Console\\Download.');
        noi('Dừng nhận ' + ten + ': file quá lớn.'); return;
      }
      khuc.push(u); if (x.dang) tienDo(x, da); stream.sendAck('OK', 0x0000);
    };
    stream.onend = function(){
      if (dung) return;
      var url = URL.createObjectURL(new Blob(khuc, {type: 'application/octet-stream'})); khuc = [];   /* R-4: khong dung mime cua may remote (text/html mo tab moi se chay duoi origin Console) */
      xong(x, 'ok', 'Nhận xong · ' + co(da));
      var a = h('a', {href:url, download:ten, cls:'tep-luu', text:'Lưu về máy'});
      a.addEventListener('click', function(){ setTimeout(function(){ a.textContent = 'Lưu lại'; x.tt.textContent = 'Đã lưu về máy · ' + co(da); }, 50); });
      x.nut.appendChild(a); noi('Đã nhận ' + ten + '. Bấm Lưu về máy để tải xuống.');
    };
    stream.sendAck('OK', 0x0000);      /* ack MO DAU: guacd chi day blob sau khi trinh duyet nhan luong */
  }

  /* ---------- cột "Lấy file": liệt kê ổ Console (đối tượng filesystem của guacd; không thấy ổ khác của máy remote) ----------
     Tên trong ổ do máy remote đặt: chỉ hiện qua textContent đã lọc; tên máy chủ sẽ chặn thì KHÔNG xin (máy chủ chặn `get` im lặng). */
  function tenCuoi(duong){ var p = String(duong).split(/[\/\\]/).filter(Boolean); return p.length ? p[p.length - 1] : ''; }
  function xinDuoc(duong){ var p = String(duong).replace(/^[\/\\]/, '').split(/[\/\\]/); return duong.length <= 1024 && p.every(tenHopLe); }
  function ttKho(t){ var e = $('tep-o-tt'); e.textContent = t || ''; e.hidden = !t; }
  function lietKe(){
    if (!KHO || NGAT || !$('tep-o')) return;
    var duong = NGAN[NGAN.length - 1], a = document.activeElement;
    if (a && ($('tep-o').contains(a) || a === $('tep-len-tren'))){ GIU = a.getAttribute('data-duong') || ''; $('tep-lai').focus(); }
    $('tep-len-tren').disabled = NGAN.length < 2;
    $('tep-duong').textContent = 'Console\\' + NGAN.slice(1).map(function(d){ return tenAnToan(tenCuoi(d)); }).join('\\');
    ttKho('Đang đọc ổ Console...');
    $('tep-o').textContent = '';
    /* guacd không trả lời gì khi thư mục đã bị xóa: tự báo thay vì chờ mãi */
    clearTimeout(HEN_LK);
    HEN_LK = setTimeout(function(){ ttKho('Không đọc được thư mục (có thể đã bị xóa). Bấm Làm mới hoặc ↑ Lên.'); }, window.CS_TEP_CHO_LIET_KE || 10000);
    KHO.requestInputStream(duong, function(stream, mime){
      var khuc = [], dai = 0;
      if (mime !== Guacamole.Object.STREAM_INDEX_MIMETYPE){ stream.sendAck('Không phải thư mục', 0x0300); return; }
      stream.onblob = function(d){
        var u = b64(d); dai += u.length;
        if (dai > 2 * 1024 * 1024){ khuc = []; clearTimeout(HEN_LK); ttKho('Thư mục quá nhiều file, không hiện được. Chia vào thư mục con trên máy remote.'); stream.sendAck('Quá lớn', 0x0300); return; }
        khuc.push(u); stream.sendAck('OK', 0x0000);
      };
      stream.onend = function(){
        /* Thư viện ghép câu trả lời cho yêu cầu CŨ NHẤT cùng đường dẫn, nên lọc theo thư mục đang xem, không theo số lượt. */
        if (NGAT || duong !== NGAN[NGAN.length - 1]) return;
        clearTimeout(HEN_LK);
        var m;
        try { var n = khuc.reduce(function(a, u){ return a + u.length; }, 0), gop = new Uint8Array(n), i = 0;
          khuc.forEach(function(u){ gop.set(u, i); i += u.length; }); m = JSON.parse(new TextDecoder('utf-8').decode(gop)); }
        catch (e){ ttKho('Không đọc được danh sách. Bấm Làm mới để thử lại.'); return; }
        veKho(m);
      };
      stream.sendAck('OK', 0x0000);
    });
  }
  function veKho(m){
    var goc = $('tep-o'); goc.textContent = '';
    var ds = Object.keys(m || {}).map(function(d){ return {duong:d, ten:tenCuoi(d), thuMuc:m[d] === Guacamole.Object.STREAM_INDEX_MIMETYPE}; })
      .sort(function(a, b){ return (b.thuMuc - a.thuMuc) || a.ten.localeCompare(b.ten, 'vi'); });
    ttKho(!ds.length ? 'Thư mục trống. Trên máy remote chép file vào ổ Console rồi bấm Làm mới.' : (ds.length > 500 ? 'Chỉ hiện 500 mục đầu.' : ''));
    ds.slice(0, 500).forEach(function(x){
      var duoc = xinDuoc(x.duong), ten = tenAnToan(x.ten);
      var nut = h('button', {type:'button', disabled:!duoc, 'data-duong':x.duong, 'aria-label':(x.thuMuc ? 'Mở thư mục ' : 'Lấy file ') + ten, text:x.thuMuc ? 'Mở' : 'Lấy'});
      nut.addEventListener('click', function(){ if (NGAT) return; if (x.thuMuc){ NGAN.push(x.duong); lietKe(); } else lay(x.duong, ten); });
      goc.appendChild(h('li', {cls:x.thuMuc ? 'thu-muc' : 'tep'}, [h('span', {cls:'ten', title:ten, text:(x.thuMuc ? '▸ ' : '') + ten}),
        duoc ? null : h('small', {text:'Tên bị chặn: đổi tên trên máy remote'}), nut]));
    });
    if (GIU !== null && document.activeElement === $('tep-lai')){   /* người dùng chưa chuyển đi đâu: trả focus về đúng mục cũ, không có thì mục đầu */
      var nutDs = Array.prototype.slice.call(goc.querySelectorAll('button:not([disabled])'));
      var dich = nutDs.filter(function(n){ return n.getAttribute('data-duong') === GIU; })[0] || nutDs[0];
      if (dich) dich.focus();
    }
    GIU = null;
  }
  function lay(duong, ten){
    clearTimeout(HEN_LAY);
    HEN_LAY = setTimeout(function(){ ttKho('Không lấy được ' + ten + ' (có thể đã bị xóa). Bấm Làm mới.'); }, window.CS_TEP_CHO_LIET_KE || 10000);
    KHO.requestInputStream(duong, function(stream, mime){ clearTimeout(HEN_LAY); nhan(stream, mime, ten); });
  }

  /* ---------- kéo thả cả cửa sổ ---------- */
  function coFile(e){ var t = e.dataTransfer && e.dataTransfer.types; return t && Array.prototype.indexOf.call(t, 'Files') >= 0; }
  function keoTha(tha){
    var sau = 0;
    window.addEventListener('dragenter', function(e){ if (!coFile(e)) return; e.preventDefault(); sau++; tha.hidden = false; });
    window.addEventListener('dragover', function(e){ if (!coFile(e)) return; e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; });
    window.addEventListener('dragleave', function(e){ if (!coFile(e)) return; if (--sau <= 0){ sau = 0; tha.hidden = true; } });
    window.addEventListener('drop', function(e){ e.preventDefault(); sau = 0; tha.hidden = true; if (coFile(e)) guiNhieu(e.dataTransfer.files); });
  }

  /* ---------- phiên ngắt khi đang truyền ---------- */
  var NGAT = false;
  function ngat(){
    NGAT = true;
    clearTimeout(HEN_LK); clearTimeout(HEN_LAY);
    /* màn hẹp hơn 1201px: bảng đè lên thông báo ngắt phiên, nên thu bảng (bấm nút Truyền file để xem lại) */
    if (window.innerWidth < 1201 && !$('tep-khung').hidden){ if ($('tep-khung').contains(document.activeElement)) $('b-tep').focus(); moKhung(false); }
    DS.forEach(function(x){ if (x.dang) xong(x, 'loi', 'Dở dang: phiên đã ngắt, file tạm trên Console đã bị xóa.'); });
    if ($('tep-them')){ $('tep-them').disabled = true; $('tep-them').textContent = 'Phiên đã ngắt'; $('tep-lai').disabled = true; $('tep-len-tren').disabled = true;
      $('tep-o').textContent = ''; ttKho('Phiên đã ngắt: ổ Console đã bị xóa.'); }
  }

  window.CSRdpTep = {
    gan: function(client, o){
      O = o || {}; C = client;
      if (!O.tep) return;                       /* không có quyền remote-file: không hiện nút, không nhận file */
      dung();
      if (O.tep === '1'){ C.onfile = nhan; C.onfilesystem = function(doiTuong){ KHO = doiTuong; if (!$('tep-khung').hidden) lietKe(); }; }
      var cu = C.onstatechange;
      C.onstatechange = function(s){ if (cu) cu(s); if (s === 5) ngat(); };
      window.addEventListener('beforeunload', function(e){ if (DEM_DANG){ e.preventDefault(); e.returnValue = ''; } });
    },
    /* true khi focus đang ở thanh công cụ / bảng file: phím đi vào giao diện, KHÔNG gửi sang máy remote */
    giuPhim: function(){ var a = document.activeElement; return !!(a && a !== document.body && a.closest && a.closest('#thanh,#tep-khung')); },
    MA_LOI: MA_LOI
  };
})();
