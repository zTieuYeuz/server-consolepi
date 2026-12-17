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
node -e 'const [a,b]=process.versions.node.split(".").map(Number);process.exit(a>20||(a==20&&b>=4)?0:1)' 2>/dev/null \
  || { echo "LOI: can Node >= 20.4 (dang co: $(node -v 2>/dev/null || echo khong co))." >&2; exit 2; }
DAU="$VER-$(sha256sum "$BAN_VA" | cut -c1-16)"                  # doi patch -> cai lai
if [ -f "$DICH/app/.da-cai-$DAU" ] && [ -f "$DICH/app/dist/index.html" ] && [ -d "$DICH/app/node_modules" ]; then echo "Uptime Kuma $VER (duong dan con) da co trong $DICH/app"; exit 0; fi

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
if [ -n "${KUMA_SRC_TGZ:-}" ]; then cp "$KUMA_SRC_TGZ" "$TMP/src.tgz"            # NGOAI TUYEN: dung tep ma nguon da co san (van kiem SHA256 ghim ben duoi)
else curl -fsSL --retry 3 -o "$TMP/src.tgz" "$URL/archive/refs/tags/$VER.tar.gz"; fi
NPM_CA=(); [ -n "${KUMA_NPM_CACHE:-}" ] && NPM_CA=(--offline --cache "$KUMA_NPM_CACHE")      # NGOAI TUYEN: npm ci chi dung cache da nap san (thu muc cache cua npm)
echo "$SHA_SRC  $TMP/src.tgz" | sha256sum -c - >/dev/null || { echo "LOI: ma nguon Kuma sai SHA256 (khong cai)." >&2; exit 3; }

mkdir -p "$DICH"
MOI="$DICH/app.moi"; rm -rf "$MOI"; mkdir -p "$MOI"
trap 'rm -rf "$TMP" "$MOI"' EXIT                                 # that bai o buoc nao thi KHONG de lai ban cai nua chung (app/ cu giu nguyen)
tar -xzf "$TMP/src.tgz" -C "$MOI" --strip-components=1
( cd "$MOI" && patch -p1 --dry-run -s < "$BAN_VA" && patch -p1 -s < "$BAN_VA" ) \
  || { echo "LOI: khong ap duoc ban va duong dan con len Kuma $VER (khong cai)." >&2; exit 5; }
( cd "$MOI" && NODE_OPTIONS="--max-old-space-size=2048" npm ci "${NPM_CA[@]}" --no-audit --no-fund --loglevel=error && NODE_OPTIONS="--max-old-space-size=2048" npm run build >"$TMP/build.log" 2>&1 ) \
  || { tail -20 "$TMP/build.log" 2>/dev/null >&2; echo "LOI: npm ci / build giao dien Kuma that bai (khong cai)." >&2; exit 4; }
grep -q '/giam-sat/app/assets/' "$MOI/dist/index.html" || { echo "LOI: dist khong co duong dan con (/giam-sat/app/assets/) - build sai (khong cai)." >&2; exit 4; }
( cd "$MOI" && npm prune --omit=dev --no-audit --no-fund --loglevel=error && rm -rf node_modules/.cache tmp ) || { echo "LOI: npm prune that bai (khong cai)." >&2; exit 4; }
[ -f "$MOI/server/server.js" ] && [ -d "$MOI/node_modules/express" ] || { echo "LOI: thieu server/node_modules sau khi bo goi dev (khong cai)." >&2; exit 4; }
HASH_DIST="$(cd "$MOI/dist" && find . -type f ! -name '*.gz' ! -name '*.br' | LC_ALL=C sort | xargs sha256sum | sha256sum | cut -c1-64)"
printf 'kuma %s\nban-va %s\ndist %s\n' "$VER" "$(sha256sum "$BAN_VA" | cut -c1-64)" "$HASH_DIST" > "$MOI/.da-cai-$DAU"
rm -rf "$DICH/app.cu"; [ -d "$DICH/app" ] && mv "$DICH/app" "$DICH/app.cu"
mv "$MOI" "$DICH/app" || { rm -rf "$DICH/app"; mv "$DICH/app.cu" "$DICH/app"; exit 6; }; rm -rf "$DICH/app.cu"
chmod -R go-w "$DICH/app"; chmod -R a+rX "$DICH/app"       # chu so huu root; tai khoan dich vu chi DOC, khong sua ma duoc
echo "Da cai Uptime Kuma $VER (duong dan con /giam-sat/app/) vao $DICH/app"
