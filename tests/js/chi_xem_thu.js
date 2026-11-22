// Thu hanh vi chi-xem.js voi DOM gia toi thieu (khong co jsdom): node chi_xem_thu.js <duong-dan-chi-xem.js>
const fs = require('fs'), assert = require('assert');
function El(tag, a) { this.tagName = tag.toUpperCase(); this.attrs = a || {}; this.kids = []; this.parent = null; this.cls = new Set(); this.__t = ''; this.type = this.attrs.type || ''; if (/^(input|button|select|textarea)$/.test(tag)) this.disabled = false; this.classList = { add: (c) => this.cls.add(c), contains: (c) => this.cls.has(c) }; }
El.prototype = {
  nodeType: 1,
  setAttribute(k, v) { this.attrs[k] = String(v); }, getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }, hasAttribute(k) { return k in this.attrs; },
  removeChild(c) { this.kids = this.kids.filter((k) => k !== c); },
  appendChild(c) { return this.add(c); }, get parentNode() { return this.parent; },
  add(c) { c.parent = this; this.kids.push(c); return c; },
  set className(v) { v.split(' ').forEach((c) => this.cls.add(c)); },
  get firstChild() { return this.kids[0] || null; },
  insertBefore(n) { n.parent = this; this.kids.unshift(n); },
  get textContent() { return this.__t; }, set textContent(v) { this.__t = v; },
  all() { return this.kids.reduce((a, k) => a.concat([k], k.all()), []); },
  closest(sel) { for (let e = this; e; e = e.parent) if (e.matches(sel)) return e; return null; },
  matches(sel) { return sel.split(',').some((s) => { s = s.trim(); const m = /^([a-z]*)(?:\[([a-z-]+)(?:=([a-z]+))?\])?(?:\.([\w-]+))?$/i.exec(s); if (!m) return false;
    if (m[1] && this.tagName !== m[1].toUpperCase()) return false; if (m[2] && !(m[2] in this.attrs && (!m[3] || this.attrs[m[2]] === m[3]))) return false; if (m[4] && !this.cls.has(m[4])) return false; return true; }); },
  querySelectorAll(sel) { return this.all().filter((e) => e.matches(sel)); },
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; },
};
function Form(act, method) { const f = new El('form', { action: act, method }); return f; }
const body = new El('body'); const evs = {};
global.window = global; global.location = { href: 'http://pi/logs', origin: 'http://pi' };
global.document = { readyState: 'complete', body, documentElement: body, addEventListener(e, f) { (evs[e] = evs[e] || []).push(f); }, getElementById() { return null; }, createElement: (t) => new El(t) };
let goi = 0; global.fetch = () => { goi++; return Promise.resolve({ ok: true }); };
global.CS_QUYEN = { m: 'xem', t: [['/logs', 0, 'p'], ['/uem', 1, 'p'], ['/uem/trien-khai/kho', 0, 'p'], ['/tai-khoan', 1, 'p'], ['/remote/bat', 0, 'e'], ['^/uem/may/[^/]+/tu-xa(/|$)', 0, 'r']] };
// form POST sang chuc nang chi xem -> bi khoa; form GET khong; form sang chuc nang co quyen ghi khong; ngoai le data-cho-phep
const f1 = body.add(Form('/logs/xoa', 'post')); const i1 = f1.add(new El('input', { type: 'text' })); const b1 = f1.add(new El('button', { type: 'submit' })); const h1 = f1.add(new El('input', { type: 'hidden' }));
const f2 = body.add(Form('/logs', 'get')); const b2 = f2.add(new El('button', {}));
const f3 = body.add(Form('/uem/profiles-x', 'post')); const b3 = f3.add(new El('button', {}));
const f4 = body.add(Form('/tai-khoan/api/mat-khau', 'post')); const b4 = f4.add(new El('button', {}));
const f5 = body.add(Form('/uem/trien-khai/kho/luu', 'post')); const b5 = f5.add(new El('button', {}));
const f6 = body.add(Form('/logs/xoa', 'post')); const b6 = f6.add(new El('button', { 'data-cho-phep': '' }));
const f7 = body.add(Form('/remote/bat', 'post')); const b7 = f7.add(new El('button', {}));
const f8 = body.add(Form('/khong/khai', 'post')); const b8 = f8.add(new El('button', {}));
const n1 = body.add(new El('button', {})); n1.textContent = '🗑️ Xóa máy';        // nut ngoai form, dong tu ghi
const n2 = body.add(new El('button', {})); n2.textContent = 'Làm mới';         // doc
const n3 = body.add(new El('button', { onclick: "fetch('/x',{method:'POST'})" })); n3.textContent = 'Đi';
const n4 = body.add(new El('button', { 'data-ghi': '' })); n4.textContent = 'Tùy';
const n5 = body.add(new El('button', {})); n5.textContent = 'Xóa lọc'; n5.attrs['data-cho-phep'] = '';
eval(fs.readFileSync(process.argv[2], 'utf8'));
const khoa = (e) => e.cls.has('cs-chi-xem') && e.attrs['aria-disabled'] === 'true' && e.disabled === true;
assert(khoa(i1) && khoa(b1) && !h1.disabled, 'form POST chi xem'); assert(f1.firstChild.cls.has('cs-chi-xem-ghi'), 'chu thich Chi xem');
assert(!b2.disabled, 'form GET');
assert(!b3.disabled, 'tien to /uem co quyen ghi'); assert(!b4.disabled, '/tai-khoan co quyen'); assert(khoa(b5), 'tien to dai nhat /uem/trien-khai/kho');
assert(!b6.disabled, 'data-cho-phep'); assert(khoa(b7), 'duong dan chinh xac Super'); assert(khoa(b8), 'chua khai tren trang chi xem');
assert(khoa(n1) && !n2.disabled && khoa(n3) && khoa(n4) && !n5.disabled, 'nut ngoai form');
// fetch ghi bi chan, GET va ghi co quyen di qua
(async () => {
  let r = await fetch('/logs/xoa', { method: 'POST' }); assert.strictEqual(r.status, 403); assert.strictEqual(goi, 0);
  await fetch('/logs'); await fetch('/tai-khoan/api/mat-khau', { method: 'POST' }); await fetch('/uem/may/1/x', { method: 'DELETE' });
  assert.strictEqual(goi, 3, 'GET / ghi co quyen khong bi chan'); r = await fetch('/uem/may/9/tu-xa/vnc', { method: 'POST' }); assert.strictEqual(r.status, 403);
  console.log('OK');
})().catch((e) => { console.error(e); process.exit(1); });
