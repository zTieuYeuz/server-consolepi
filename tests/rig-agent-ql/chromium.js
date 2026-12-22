// Thu trang Agent bang Chromium that (Playwright qua Node, module lay tu thu muc khac, chi doc). Dung: NODE_PATH=<node_modules co playwright-core> node chromium.js <cong> <tep-cookie> <thu-muc-anh>
const { chromium } = require('playwright-core');
const fs = require('fs');
const [cong, tepCk, anh] = process.argv.slice(2);
const KQ = {};
(async () => {
  const br = await chromium.launch({ executablePath: process.env.HOME + '/.cache/ms-playwright/chromium-1259/chrome-linux64/chrome', args: ['--no-sandbox'] });
  const ctx = await br.newContext({ viewport: { width: 1366, height: 900 } });
  await ctx.addCookies([{ name: 'session', value: fs.readFileSync(tepCk, 'utf8').trim(), domain: '127.0.0.1', path: '/' }]);
  const pg = await ctx.newPage();
  const loi = []; pg.on('pageerror', e => loi.push(String(e)));
  const dialogs = []; pg.on('dialog', d => { dialogs.push(d.message()); d.accept(); });
  const hoi = [];   // hop xac nhan RIENG cua Console (window.confirm bi thay): doc noi dung roi bam OK bang ban phim
  async function xacNhan(chiHuy) { await pg.waitForSelector('#xn-nen', { state: 'visible', timeout: 5000 }); hoi.push(await pg.textContent('#xn-noi')); if (chiHuy) { await pg.click('#xn-huy'); return; } await Promise.all([pg.waitForNavigation(), pg.keyboard.press('Enter')]); }
  const goc = 'http://127.0.0.1:' + cong + '/uem/quan-ly-agent';
  await pg.goto(goc);
  KQ.tieu_de = (await pg.textContent('h1')).includes('Agent');
  const txt = await pg.innerText('body');
  KQ.co_ban_moi = txt.includes('Có bản mới') && txt.includes('Wazuh 5.0.0, 2');
  KQ.co_san = txt.includes('Có sẵn, chưa quản') && txt.includes('Nút Tiếp nhận sẽ có ở bản sau');
  KQ.lan_cuoi = txt.includes('Lần cuối');
  KQ.zabbix = txt.includes('Chưa hỗ trợ');
  KQ.chua_cai = txt.includes('Chưa cài');
  const conLai = pg.locator('form[action$="/nang/con-lai"] button').first();
  KQ.nut_con_lai_khoa_ban_dau = await conLai.isDisabled();
  await pg.screenshot({ path: anh + '/1-trang-agent.png', fullPage: true });
  // ban phim: Tab toi o chon dau tien, Space chon, toi nut Cai, Enter
  await pg.focus('#qa-tat');
  await pg.keyboard.press('Space');
  KQ.chon_tat_ca_bang_ban_phim = (await pg.locator('input.qa-chon:checked').count()) >= 2;
  await pg.keyboard.press('Space');
  KQ.bo_chon_bang_ban_phim = (await pg.locator('input.qa-chon:checked').count()) === 0;
  // khong chon may: bam Cai -> thong bao, khong gui
  await pg.getByRole('button', { name: 'Cài', exact: true }).click();
  KQ.chua_chon_may_co_canh_bao = dialogs.some(d => d.includes('Chưa chọn máy'));
  // chon m-moi bang ban phim roi Cai (hoi xac nhan)
  dialogs.length = 0;
  await pg.focus('input.qa-chon[value="m-moi"]');
  await pg.keyboard.press('Space');
  await pg.getByRole('button', { name: 'Cài', exact: true }).focus();
  await pg.keyboard.press('Enter');
  await xacNhan(false);
  KQ.hoi_xac_nhan_truoc_khi_cai = hoi.some(d => d.includes('Cài lên các máy đã chọn') && d.includes('Wazuh'));
  const tb = await pg.innerText('body');
  KQ.da_ra_lenh = tb.includes('Đã ra lệnh');
  await pg.waitForTimeout(6000);
  await pg.goto(goc);
  const t2 = await pg.innerText('body');
  KQ.cai_xong_hien_dang_chay = t2.includes('Đã hoàn tất') || /M-MOI[\s\S]{0,400}Đang chạy/.test(t2);
  await pg.screenshot({ path: anh + '/2-sau-khi-cai.png', fullPage: true });
  // cap nhat 2 buoc
  dialogs.length = 0;
  await Promise.all([pg.waitForNavigation(), pg.click('form[action$="/nang/thu"] button')]);
  await pg.waitForTimeout(6000);
  await pg.goto(goc);
  const t3 = await pg.innerText('body');
  KQ.thu_dat = t3.includes('Máy thử ĐẠT');
  const conLai2 = pg.locator('form[action$="/nang/con-lai"] button').first();
  KQ.nut_con_lai_sang_sau_thu_dat = !(await conLai2.isDisabled());
  await pg.screenshot({ path: anh + '/3-thu-dat.png', fullPage: true });
  await pg.focus('form[action$="/nang/con-lai"] button');
  await pg.keyboard.press('Enter');
  await xacNhan(false);
  KQ.hoi_xac_nhan_con_lai = hoi.some(d => d.includes('Cập nhật tất cả các máy còn lại'));
  let t4 = '';
  for (let i = 0; i < 20; i++) { await pg.waitForTimeout(1500); await pg.goto(goc); t4 = await pg.innerText('body'); if (!t4.includes('Có bản mới: Wazuh')) break; }
  KQ.sau_cap_nhat_het_banner = !t4.includes('Có bản mới: Wazuh') && t4.includes('Hoàn tất');
  await pg.screenshot({ path: anh + '/4-sau-cap-nhat.png', fullPage: true });
  KQ.khong_loi_js = loi.length === 0;
  console.log('KETQUA ' + JSON.stringify(KQ));
  await br.close();
})().catch(e => { console.log('LOI ' + e); process.exit(1); });
