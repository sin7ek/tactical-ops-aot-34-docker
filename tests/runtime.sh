#!/bin/bash
set -euo pipefail
tmp=$(mktemp -d)
trap 'sudo rm -rf "$tmp"' EXIT
mkdir -p "$tmp/System"
printf '[Engine.GameInfo]\nAdminPassword=game-secret\n' > "$tmp/System/TacticalOps-Server.ini"
cp "$tmp/System/TacticalOps-Server.ini" "$tmp/System/Default.ini"
cat > "$tmp/System/ucc-bin" <<'EOF'
#!/bin/bash
set -e
test "$(id -u)" = 99
test "$(id -g)" = 100
test "$(umask)" = 0002
test "$HOME" = /server
getent passwd 99 >/dev/null
test -z "$WEBADMIN_PASSWORD"
echo ok > runtime-check
EOF
docker run --rm -v "$tmp:/server" -e PUID=99 -e PGID=100 -e UMASK=002 -e ENABLE_WEBADMIN=true -e WEBADMIN_USER=custom -e WEBADMIN_PASSWORD=test-only tacticalops:ci
test "$(sudo cat "$tmp/System/runtime-check")" = ok
test "$(sudo stat -c '%u:%g' "$tmp/System/runtime-check")" = 99:100
sudo grep -Fxq 'AdminPassword=game-secret' "$tmp/System/TacticalOps-Server.ini"
echo 'Container runtime regression test passed'
