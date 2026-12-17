// Console System - thiet lap Uptime Kuma LAN DAU qua duong CHINH THUC cua Kuma (su kien socket.io), khong sua DB tay.
// Chay boi root (tuong lua chi cho root + nginx toi 127.0.0.1:3001) sau khi Kuma len, TRUOC khi cong ngoai mo. Dung: node kuma-khoi-tao.js <thu-muc-app-kuma>
// Viec: (1) chua co tai khoan -> `setup` voi mat khau NGAU NHIEN (chi ton tai trong tien trinh nay, khong in/ghi ra dau) -> `login` -> setSettings{disableAuth:true};
//       (2) da thiet lap -> chi kiem Kuma o che do tu dang nhap (autoLogin). Ma thoat: 0 = san sang; 3 = Kuma doi dang nhap rieng (loginRequired); khac = loi.
"use strict";
const path = require("path");
const crypto = require("crypto");
const { io } = require(path.join(process.argv[2] || "/opt/uptime-kuma/app", "node_modules", "socket.io-client"));

const URL = "http://127.0.0.1:" + (process.env.KUMA_PORT || 3001);
const TIME_OUT = 30000;

function ket_noi() {
    return io(URL, { transports: ["websocket"], reconnection: false, timeout: TIME_OUT });
}

// Cho mot trong cac su kien dau tien Kuma gui sau khi noi: "setup" | "loginRequired" | "autoLogin"
function cho_trang_thai(s) {
    return new Promise((ok, loi) => {
        const t = setTimeout(() => loi(new Error("het gio cho Kuma")), TIME_OUT);
        for (const ev of ["setup", "loginRequired", "autoLogin"]) {
            s.once(ev, () => { clearTimeout(t); ok(ev); });
        }
        s.once("connect_error", (e) => { clearTimeout(t); loi(new Error("khong noi duoc Kuma: " + e.message)); });
    });
}

function goi(s, ev, ...args) {
    return new Promise((ok, loi) => {
        const t = setTimeout(() => loi(new Error("het gio: " + ev)), TIME_OUT);
        s.emit(ev, ...args, (r) => { clearTimeout(t); ok(r); });
    });
}

async function main() {
    let s = ket_noi();
    let tt = await cho_trang_thai(s);
    if (tt === "setup") {
        const mk = crypto.randomBytes(24).toString("base64url") + "aA1!";   // du manh cho bo kiem do manh cua Kuma
        let r = await goi(s, "setup", "console", mk);
        if (!r.ok) throw new Error("setup that bai: " + r.msg);
        r = await goi(s, "login", { username: "console", password: mk, token: "" });
        if (!r.ok) throw new Error("login that bai");
        r = await goi(s, "setSettings", { disableAuth: true, entryPage: "dashboard" }, mk);
        if (!r.ok) throw new Error("setSettings that bai: " + r.msg);
        s.close();
        s = ket_noi();
        tt = await cho_trang_thai(s);
    }
    s.close();
    if (tt === "autoLogin") return 0;
    if (tt === "loginRequired") return 3;
    return 4;                                     // "setup" van con sau khi setup: bat thuong
}

main().then((c) => process.exit(c), (e) => { console.error("kuma-khoi-tao:", e.message); process.exit(1); });
