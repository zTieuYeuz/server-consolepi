#!/bin/bash
# Console System - (c) 2026 zTieuYeuz. All rights reserved.
# Bat HTTPS cong 443 cho giao dien web: tao CA web rieng + chung chi (neu chua co), ghi /etc/nginx/console-pi-web-tls/https.conf, nginx -t, nap lai.
# Loi thi go file do: nginx van chay cong 80. Chay: sudo bash cai-web-tls.sh
[ "$(id -u)" = 0 ] || { echo "Chay bang sudo."; exit 1; }
D=${CONSOLE_PI_DIR:-/opt/console-pi}
[ -d "$D/consolesystem" ] || D="$(cd "$(dirname "$0")/.." && pwd)/src"
cd "$D" || exit 1
PYTHONPATH="$D" python3 - <<'PYEOF'
import sys
from consolesystem.core import web_tls
ok, tb = web_tls.bat()
print(tb)
sys.exit(0 if ok else 1)
PYEOF
