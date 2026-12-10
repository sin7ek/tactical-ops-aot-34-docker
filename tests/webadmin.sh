#!/bin/bash
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export SYSTEM_DIR="$tmp/System" ENABLE_WEBADMIN=true WEBADMIN_USER=custom WEBADMIN_PASSWORD='a&b/c\z=$x' WEBADMIN_PORT=5090
export PUID=0 PGID=0
mkdir -p "$SYSTEM_DIR"
cat > "$SYSTEM_DIR/ucc-bin" <<'EOF'
#!/bin/bash
printf '%s\n' "$@" > launch.args
EOF
printf '[Engine.GameInfo]\r\nAdminPassword=game-secret\r\n[Engine.GameEngine]\r\nServerActors=Other.Actor\r\n;ServerActors=UWeb.WebServer\r\n[UWeb.WebServer]\r\nlistenport=8080\r\n' > "$SYSTEM_DIR/TacticalOps-Server.ini"
printf '[Engine.GameInfo]\nAdminPassword=default-game-secret\n[UTServerAdmin.UTServerAdmin]\nAdminUsername=admin\nAdminPassword=admin\nAdminPassword=duplicate\n' > "$SYSTEM_DIR/Default.ini"
bash ./start.sh
for f in "$SYSTEM_DIR/Default.ini" "$SYSTEM_DIR/TacticalOps-Server.ini"; do
  grep -Fxq 'AdminUsername=custom' "$f"
  grep -Fxq "AdminPassword=$WEBADMIN_PASSWORD" "$f"
  test "$(grep -Fxc "AdminPassword=$WEBADMIN_PASSWORD" "$f")" = 1
done
ini="$SYSTEM_DIR/TacticalOps-Server.ini"
grep -Fxq 'AdminPassword=game-secret' "$ini"
grep -Fxq 'AdminPassword=default-game-secret' "$SYSTEM_DIR/Default.ini"
grep -Fxq 'ServerActors=Other.Actor' "$ini"
grep -Fxq 'ServerActors=UWeb.WebServer' "$ini"
grep -Fxq 'ListenPort=5090' "$ini"
grep -Fxq 'bEnabled=True' "$ini"
grep -Fxq 'ini=TacticalOps-Server.ini' "$SYSTEM_DIR/launch.args"
cp "$ini" "$tmp/before"
bash ./start.sh
cmp "$ini" "$tmp/before"
ENABLE_WEBADMIN=false bash ./start.sh
grep -Fxq 'bEnabled=False' "$ini"
if WEBADMIN_PORT=99999 bash ./start.sh; then exit 1; fi
echo 'WebAdmin regression tests passed'
