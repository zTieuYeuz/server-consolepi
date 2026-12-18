#!/bin/bash
# Console System - dung Uptime Kuma 2.5.13 CHAY DUOI DUONG DAN CON /giam-sat/app/ (nam trong Console, cung nguon). Dung: tools/cai-uptime-kuma.sh [thu-muc-dich] (mac dinh /opt/uptime-kuma)
# CHAY LUC DONG GOI ISO / goi cap nhat (can mang, Node >= 20.4, npm, patch, curl, tar; ~2 GB RAM, vai phut): thu muc ket qua <dich>/app duoc dong goi san, MAY NGUOI DUNG KHONG CHAY SCRIPT NAY va khong can mang.
#   1) ma nguon Kuma: tai tu GitHub, KIEM SHA256 da ghim.  2) ap tools/kuma-ban-va/duong-dan-con.patch (ban va cua Console; thieu patch/khong ap duoc -> DUNG, khong cai gi).
#   (Ngoai tuyen: KUMA_SRC_TGZ=<tep ma nguon> va KUMA_NPM_CACHE=<thu muc cache npm da nap san>: khong can mang; ma nguon van kiem SHA256.)
#   3) npm ci theo package-lock.json cua Kuma (npm kiem integrity tung goi), build giao dien (vite) voi base /giam-sat/app/, bo goi dev.
# GHIM: ma nguon (SHA256) + patch + lockfile. KHONG ghim duoc SHA cua dist (build khong bat buoc giong het giua may/Node); hash cay dist ghi vao .da-cai-* de doi chieu. Dist bo san cua Kuma KHONG dung duoc (duong dan goc /).
# Kien truc: node_modules co goi nhi phan theo kien truc may dong goi (x64 / arm64) - dong goi tren may cung kien truc voi may dich.
# Chay lai khi da dung phien ban + patch -> khong lam gi (idempotent). KHONG commit ma Kuma vao repo.
set -euo pipefail
VER="2.5.13"
SHA_SRC="9968240ba82b8d2de27debf1f8031d3f75106db53df4f283997a6425c4140d1e"
DICH="${1:-/opt/uptime-kuma}"
URL="https://github.com/louislam/uptime-kuma"
BAN_VA="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/kuma-ban-va/duong-dan-con.patch"

if [ "${KUMA_KIEM_SHA:-}" = "1" ]; then echo "$VER $SHA_SRC"; exit 0; fi   # cho test doc dung gia tri ghim
for c in node npm patch curl tar sha256sum; do command -v "$c" >/dev/null 2>&1 || { echo "LOI: thieu lenh '$c' (can de dung Kuma)." >&2; exit 2; }; done
[ -f "$BAN_VA" ] || { echo "LOI: thieu $BAN_VA" >&2; exit 2; }
NV=$(node -v 2>/dev/null | sed 's/^v//'); IFS=. read -r NA NB NC <<<"$NV"
[[ "${NA:-}" =~ ^[0-9]+$ && "${NB:-}" =~ ^[0-9]+$ && "${NC:-}" =~ ^[0-9]+$ ]] && { [ "$NA" -gt 20 ] || { [ "$NA" -eq 20 ] && [ "$NB" -ge 4 ]; }; } \
  || { echo "LOI: can Node >= 20.4 (dang co: ${NV:-khong co})." >&2; exit 2; }
# CVE-2026-143945 (V8 JSON.parse use-after-free, CVSS 9.8): Node 26.0.0 toi truoc 26.15.1 KHONG duoc dung
[ "$NA" -eq 26 ] && [ "$NB" -le 15 ] && { [ "$NB" -lt 15 ] || [ "$NC" -lt 1 ]; } \
  && { echo "LOI: Node $NV bi CVE-2026-143945 (Node 26.0.0-26.15.0); dung Node 22/24 LTS hoac >= 26.15.1." >&2; exit 2; }
DAU="$VER-$(sha256sum "$BAN_VA" | cut -c1-16)"                  # doi patch -> cai lai
if [ -f "$DICH/app/.da-cai-$DAU" ] && [ -f "$DICH/app/dist/index.html" ] && [ -d "$DICH/app/node_modules" ]; then echo "Uptime Kuma $VER (duong dan con) da co trong $DICH/app"; exit 0; fi

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
if [ -n "${KUMA_SRC_TGZ:-}" ]; then cp "$KUMA_SRC_TGZ" "$TMP/src.tgz"            # NGOAI TUYEN: dung tep ma nguon da co san (van kiem SHA256 ghim ben duoi)
else curl -fsSL --retry 3 -o "$TMP/src.tgz" "$URL/archive/refs/tags/$VER.tar.gz"; fi
NPM_CA=(); [ -n "${KUMA_NPM_CACHE:-}" ] && NPM_CA=(--offline --cache "$KUMA_NPM_CACHE")      # NGOAI TUYEN: npm ci chi dung cache da nap san (thu muc cache cua npm)
echo "$SHA_SRC  $TMP/src.tgz" | sha256sum -c - >/dev/null || { echo "LOI: ma nguon Kuma sai SHA256 (khong cai)." >&2; exit 3; }

mkdir -p "$DICH"
MOI="$DICH/app.moi"; rm -rf "$MOI"
trap 'rm -rf "$TMP" "$MOI"' EXIT                                 # that bai o buoc nao thi KHONG de lai ban cai nua chung (app/ cu giu nguyen)
# kuma-4: tar/patch/npm ci/build (chay ma + script cai cua hang tram goi npm) KHONG chay bang root: tai khoan khong dac quyen (mac dinh nobody, doi bang KUMA_BUILD_USER),
# HOME + cache + TMPDIR rieng trong $TMP; root chi chep ket qua vao $DICH voi chu root. Chay khong phai root (vd tren may dong goi) thi dung chinh tai khoan do.
RUN=(); W="$TMP/w"; mkdir -p "$W/h" "$W/t"
if [ "$(id -u)" = 0 ]; then
  KU="${KUMA_BUILD_USER:-nobody}"
  id "$KU" >/dev/null 2>&1 && command -v setpriv >/dev/null 2>&1 || { echo "LOI: can tai khoan '$KU' va lenh setpriv de build khong bang root." >&2; exit 2; }
  RUN=(setpriv --reuid "$KU" --regid "$(id -g "$KU")" --clear-groups)
  chmod 711 "$TMP"; chmod a+r "$TMP/src.tgz"; chown -R "$KU" "$W"
  "${RUN[@]}" "$(command -v node)" -v >/dev/null 2>&1 || { echo "LOI: tai khoan '$KU' khong chay duoc node ($(command -v node)); cai Node vao duong dan moi nguoi doc duoc (vd /usr)." >&2; exit 2; }
fi
cp "$BAN_VA" "$W/ban-va.patch"; chmod a+r "$W/ban-va.patch"      # repo co the nam trong thu muc nguoi dung ma nobody khong doc duoc
CACHE=""; if [ -n "${KUMA_NPM_CACHE:-}" ]; then CACHE="$W/h/npm-cache"; cp -a "$KUMA_NPM_CACHE/." "$CACHE" 2>/dev/null || { mkdir -p "$CACHE"; cp -a "$KUMA_NPM_CACHE/." "$CACHE"; }; [ "$(id -u)" = 0 ] && chown -R "$KU" "$CACHE"; fi
rc=0
"${RUN[@]}" env -i PATH="$PATH" HOME="$W/h" TMPDIR="$W/t" npm_config_cache="${CACHE:-$W/h/.npm}" NODE_OPTIONS="--max-old-space-size=2048" KUMA_BAN_VA="$W/ban-va.patch" KUMA_OFFLINE="${KUMA_NPM_CACHE:+1}" \
  bash -euc 'cd "$1"; mkdir app; tar -xzf ../src.tgz -C app --strip-components=1; cd app
    patch -p1 --dry-run -s < "$KUMA_BAN_VA" && patch -p1 -s < "$KUMA_BAN_VA" || exit 5
    npm ci ${KUMA_OFFLINE:+--offline} --no-audit --no-fund --loglevel=error && npm run build >"$1/build.log" 2>&1 || exit 4
    npm prune --omit=dev --no-audit --no-fund --loglevel=error && rm -rf node_modules/.cache tmp || exit 4' _ "$W" || rc=$?
[ "$rc" = 5 ] && { echo "LOI: khong ap duoc ban va duong dan con len Kuma $VER (khong cai)." >&2; exit 5; }
[ "$rc" = 0 ] || { tail -20 "$W/build.log" 2>/dev/null >&2 || true; echo "LOI: tar / npm ci / build giao dien Kuma that bai (khong cai)." >&2; exit 4; }
cp -a "$W/app" "$MOI"; chown -hR 0:0 "$MOI"; find "$MOI" -perm /6000 ! -type l -exec chmod ug-s {} +      # postinstall cua goi npm khong duoc tao tep setuid-root                     # tu day chi root sua; ma tu tai khoan khong dac quyen chi duoc chep, khong chay
grep -q '/giam-sat/app/assets/' "$MOI/dist/index.html" || { echo "LOI: dist khong co duong dan con (/giam-sat/app/assets/) - build sai (khong cai)." >&2; exit 4; }
[ -f "$MOI/server/server.js" ] && [ -d "$MOI/node_modules/express" ] || { echo "LOI: thieu server/node_modules sau khi bo goi dev (khong cai)." >&2; exit 4; }
HASH_DIST="$(cd "$MOI/dist" && find . -type f ! -name '*.gz' ! -name '*.br' | LC_ALL=C sort | xargs sha256sum | sha256sum | cut -c1-64)"
printf 'kuma %s\nban-va %s\ndist %s\n' "$VER" "$(sha256sum "$BAN_VA" | cut -c1-64)" "$HASH_DIST" > "$MOI/.da-cai-$DAU"
rm -rf "$DICH/app.cu"; [ -d "$DICH/app" ] && mv "$DICH/app" "$DICH/app.cu"
mv "$MOI" "$DICH/app" || { rm -rf "$DICH/app"; mv "$DICH/app.cu" "$DICH/app"; exit 6; }; rm -rf "$DICH/app.cu"
chmod -R go-w "$DICH/app"; chmod -R a+rX "$DICH/app"       # chu so huu root; tai khoan dich vu chi DOC, khong sua ma duoc
# kuma-7: dich vu dang chay van giu ban cu trong bo nho (index.html/hash cu -> trang trang): chay thi try-restart; tat thi KHONG tu bat. Loi restart -> bao loi.
if command -v systemctl >/dev/null 2>&1 && systemctl is-active --quiet console-system-kuma 2>/dev/null; then
  systemctl try-restart console-system-kuma || { echo "LOI: da cai Kuma nhung khong khoi dong lai duoc console-system-kuma (chay: systemctl restart console-system-kuma)." >&2; exit 7; }
  echo "Da khoi dong lai console-system-kuma."
fi
echo "Da cai Uptime Kuma $VER (duong dan con /giam-sat/app/) vao $DICH/app"
