#!/bin/bash
# Console System - lay Uptime Kuma NGUYEN BAN (khong sua dong nao) vao mot thu muc rieng. Dung: tools/cai-uptime-kuma.sh [thu-muc-dich] (mac dinh /opt/uptime-kuma)
# Can: Node >= 20.4 (Debian trixie: goi nodejs 20.19), npm, curl, tar, mang (chay LUC DONG GOI / cai; may nguoi dung khong can mang neu thu muc da kem san).
# Ma + dist kiem SHA256 da ghim; node_modules do `npm ci` dung package-lock.json cua chinh ban nay (npm kiem integrity tung goi). Ket qua: <dich>/app/{server,dist,node_modules,...}
# Chay lai khi da dung phien ban + ma bam -> khong lam gi (idempotent). KHONG commit ma Kuma vao repo.
set -euo pipefail
VER="2.5.13"
SHA_SRC="9968240ba82b8d2de27debf1f8031d3f75106db53df4f283997a6425c4140d1e"
SHA_DIST="1b31b32c0973ddab317f1cad577bc4a24f5de836b325c1679cfdedb84ef1bc55"
DICH="${1:-/opt/uptime-kuma}"
URL="https://github.com/louislam/uptime-kuma"

if [ "${KUMA_KIEM_SHA:-}" = "1" ]; then echo "$VER $SHA_SRC $SHA_DIST"; exit 0; fi   # cho test doc dung gia tri ghim
node -e 'const [a,b]=process.versions.node.split(".").map(Number);process.exit(a>20||(a==20&&b>=4)?0:1)' 2>/dev/null \
  || { echo "LOI: can Node >= 20.4 (dang co: $(node -v 2>/dev/null || echo khong co))." >&2; exit 2; }
if [ -f "$DICH/app/.da-cai-$VER" ] && [ -f "$DICH/app/dist/index.html" ] && [ -d "$DICH/app/node_modules" ]; then echo "Uptime Kuma $VER da co trong $DICH/app"; exit 0; fi

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
curl -fsSL --retry 3 -o "$TMP/src.tgz"  "$URL/archive/refs/tags/$VER.tar.gz"
curl -fsSL --retry 3 -o "$TMP/dist.tgz" "$URL/releases/download/$VER/dist.tar.gz"
echo "$SHA_SRC  $TMP/src.tgz"   | sha256sum -c - >/dev/null || { echo "LOI: ma nguon Kuma sai SHA256 (khong cai)." >&2; exit 3; }
echo "$SHA_DIST  $TMP/dist.tgz" | sha256sum -c - >/dev/null || { echo "LOI: dist Kuma sai SHA256 (khong cai)." >&2; exit 3; }

mkdir -p "$DICH"
MOI="$DICH/app.moi"; rm -rf "$MOI"; mkdir -p "$MOI"
tar -xzf "$TMP/src.tgz" -C "$MOI" --strip-components=1
tar -xzf "$TMP/dist.tgz" -C "$MOI"
[ -f "$MOI/dist/index.html" ] || { echo "LOI: dist.tar.gz khong co dist/index.html" >&2; exit 4; }
( cd "$MOI" && npm ci --omit dev --no-audit --no-fund --loglevel=error )
touch "$MOI/.da-cai-$VER"
rm -rf "$DICH/app.cu"; [ -d "$DICH/app" ] && mv "$DICH/app" "$DICH/app.cu"
mv "$MOI" "$DICH/app"; rm -rf "$DICH/app.cu"
chmod -R go-w "$DICH/app"; chmod -R a+rX "$DICH/app"       # chu so huu root; tai khoan dich vu chi DOC, khong sua ma duoc
echo "Da cai Uptime Kuma $VER vao $DICH/app"
