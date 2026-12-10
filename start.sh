#!/bin/bash
set -e

PUID="${PUID:-0}"
PGID="${PGID:-0}"
UMASK="${UMASK:-022}"
[[ "$PUID" =~ ^[0-9]+$ && "$PGID" =~ ^[0-9]+$ && "$UMASK" =~ ^[0-7]{3,4}$ ]] || { echo "ERROR: Invalid PUID, PGID or UMASK"; exit 1; }
umask "$UMASK"

SERVER_ZIP_URL="${SERVER_ZIP_URL:-https://mirror.tactical-ops.eu/anticheat-server/servers/TO340Server-v469d-TOST4240-Nexgen113-ACE12e.zip}"
MAP="${MAP:-TO-Blister}"
GAME="${GAME:-s_SWAT.s_SWATGame}"
SERVER_INI="${SERVER_INI:-TacticalOps-Server.ini}"
EXTRA_PARAMS="${EXTRA_PARAMS:-}"
SYSTEM_DIR="${SYSTEM_DIR:-/server/System}"

ENABLE_WEBADMIN="${ENABLE_WEBADMIN:-false}"
WEBADMIN_PORT="${WEBADMIN_PORT:-5080}"
WEBADMIN_USER="${WEBADMIN_USER:-admin}"
WEBADMIN_PASSWORD="${WEBADMIN_PASSWORD:-admin}"

echo "=================================================="
echo " Tactical Ops: Assault on Terror 3.4 Docker"
echo "=================================================="
echo "Server directory: /server"
echo "System directory: ${SYSTEM_DIR}"
echo "Server ZIP URL: ${SERVER_ZIP_URL}"
echo "Map: ${MAP}"
echo "Game: ${GAME}"
echo "INI: ${SERVER_INI}"
echo "Extra params: ${EXTRA_PARAMS}"
echo "WebAdmin enabled: ${ENABLE_WEBADMIN}"
echo "WebAdmin port: ${WEBADMIN_PORT}"
echo "=================================================="

if [ ! -f "${SYSTEM_DIR}/ucc-bin" ]; then
  echo "Tactical Ops server files not found."
  echo "Downloading server pack..."

  mkdir -p /tmp/to-download
  curl -fL "${SERVER_ZIP_URL}" -o /tmp/to-download/server.zip

  echo "Extracting server pack..."
  unzip -q /tmp/to-download/server.zip -d /tmp/to-download/extracted

  echo "Looking for extracted server directory..."

  if [ -d /tmp/to-download/extracted/TO340Server ]; then
    echo "Found TO340Server directory."
    cp -a /tmp/to-download/extracted/TO340Server/. /server/
  elif [ -d /tmp/to-download/extracted/System ]; then
    echo "Found System directory at archive root."
    cp -a /tmp/to-download/extracted/. /server/
  else
    echo "ERROR: Could not find TO340Server or System directory inside zip."
    echo "Extracted contents:"
    find /tmp/to-download/extracted -maxdepth 3 -type d | sort
    exit 1
  fi

  rm -rf /tmp/to-download
fi

if [ ! -f "${SYSTEM_DIR}/ucc-bin" ]; then
  echo "ERROR: ucc-bin was not found at:"
  echo "${SYSTEM_DIR}/ucc-bin"
  echo
  echo "Current /server contents:"
  find /server -maxdepth 3 -type d | sort
  exit 1
fi

INI_PATH="${SYSTEM_DIR}/${SERVER_INI}"
DEFAULT_INI_PATH="${SYSTEM_DIR}/Default.ini"

# Edit only the requested section/key. Preserve unrelated settings (including
# Engine.GameInfo credentials), repeated array keys, and non-UTF8 game data.
ini_set() {
  local file="$1" section="$2" key="$3" value="$4" tmp
  tmp=$(mktemp "$file.tmp.XXXXXX")
  if ! INI_SECTION="$section" INI_KEY="$key" INI_VALUE="$value" LC_ALL=C awk '
    BEGIN { target=tolower(ENVIRON["INI_SECTION"]); key=tolower(ENVIRON["INI_KEY"]); value=ENVIRON["INI_VALUE"] }
    function emit() { if (active && !written) { print ENVIRON["INI_KEY"] "=" value; written=1 } }
    {
      line=$0
      sub(/\r$/, "", line)
      if (line ~ /^[ \t]*\[[^]]+\][ \t]*$/) {
        emit()
        name=line; sub(/^[ \t]*\[/,"",name); sub(/\][ \t]*$/,"",name)
        active=(tolower(name)==target)
        if (active) found=1
      }
      if (active && index(line,"=")) {
        k=substr(line,1,index(line,"=")-1)
        gsub(/^[ \t]+|[ \t]+$/,"",k)
        if (tolower(k)==key) {
          if (!written) { print ENVIRON["INI_KEY"] "=" value; written=1 }
          next
        }
      }
      print line
    }
    END { emit(); if (!found) { print ""; print "[" ENVIRON["INI_SECTION"] "]"; print ENVIRON["INI_KEY"] "=" value } }
  ' "$file" > "$tmp"; then
    rm -f "$tmp"; return 1
  fi
  chmod --reference="$file" "$tmp"
  chown --reference="$file" "$tmp"
  mv -f "$tmp" "$file"
}

case "$ENABLE_WEBADMIN" in
  true|false) ;;
  *) echo "ERROR: ENABLE_WEBADMIN must be true or false"; exit 1 ;;
esac

if [ ! -f "$INI_PATH" ]; then
  echo "ERROR: Server INI not found: $INI_PATH"
  exit 1
fi

if [ "$ENABLE_WEBADMIN" = true ]; then
  if ! [[ "$WEBADMIN_PORT" =~ ^[0-9]{1,5}$ ]] || (( 10#$WEBADMIN_PORT < 1 || 10#$WEBADMIN_PORT > 65535 )); then
    echo "ERROR: Invalid WEBADMIN_PORT"; exit 1
  fi
  if [ "$WEBADMIN_PASSWORD" = admin ] || [ "$WEBADMIN_PASSWORD" = change-me ]; then
    echo "WARNING: Default or example WebAdmin password; change it before allowing network access."
  fi
  for value in "$WEBADMIN_USER" "$WEBADMIN_PASSWORD"; do
    if [[ "$value" == *$'\n'* || "$value" == *$'\r'* ]]; then
      echo "ERROR: WebAdmin credentials cannot contain line breaks"; exit 1
    fi
  done
  echo "Configuring WebAdmin..."
  # Preserve the proven Tactical Ops actor activation workaround.
  if grep -qiE '^[[:space:]]*;[[:space:]]*ServerActors=UWeb\.WebServer[[:space:]]*$' "$INI_PATH"; then
    sed -i -E 's/^[[:space:]]*;[[:space:]]*ServerActors=UWeb\.WebServer[[:space:]]*$/ServerActors=UWeb.WebServer/I' "$INI_PATH"
  elif ! grep -qiE '^[[:space:]]*ServerActors=UWeb\.WebServer[[:space:]]*$' "$INI_PATH"; then
    if ! grep -qiE '^\[Engine\.GameEngine\][[:space:]]*$' "$INI_PATH"; then
      printf '\n[Engine.GameEngine]\n' >> "$INI_PATH"
    fi
    sed -i '/^\[Engine\.GameEngine\][[:space:]]*$/Ia ServerActors=UWeb.WebServer' "$INI_PATH"
  fi
  WEBADMIN_BACKEND="${WEBADMIN_BACKEND:-ut99}"
  case "$WEBADMIN_BACKEND" in
    ut99) WEBADMIN_CLASS=UTServerAdmin.UTServerAdmin ;;
    tactical-ops) WEBADMIN_CLASS=s_SWAT.TOServerAdmin ;;
    *) echo "ERROR: WEBADMIN_BACKEND must be ut99 or tactical-ops"; exit 1 ;;
  esac
  echo "WebAdmin backend: $WEBADMIN_CLASS"
  ini_set "$INI_PATH" UWeb.WebServer 'Applications[0]' "$WEBADMIN_CLASS"
  ini_set "$INI_PATH" UWeb.WebServer 'ApplicationPaths[0]' /ServerAdmin
  ini_set "$INI_PATH" UWeb.WebServer 'Applications[1]' UTServerAdmin.UTImageServer
  ini_set "$INI_PATH" UWeb.WebServer 'ApplicationPaths[1]' /images
  ini_set "$INI_PATH" UWeb.WebServer DefaultApplication 0
  ini_set "$INI_PATH" UWeb.WebServer bEnabled True
  ini_set "$INI_PATH" UWeb.WebServer ListenPort "$WEBADMIN_PORT"

  # Default.ini is required by some TO WebAdmin builds. Keep this workaround.
  for file in "$DEFAULT_INI_PATH" "$INI_PATH"; do
    if [ ! -f "$file" ]; then
      echo "ERROR: WebAdmin INI not found: $file"; exit 1
    fi
    ini_set "$file" UTServerAdmin.UTServerAdmin AdminUsername "$WEBADMIN_USER"
    ini_set "$file" UTServerAdmin.UTServerAdmin AdminPassword "$WEBADMIN_PASSWORD"
    if [ "$WEBADMIN_BACKEND" = tactical-ops ]; then
      ini_set "$file" s_SWAT.TOServerAdmin AdminUsername "$WEBADMIN_USER"
      ini_set "$file" s_SWAT.TOServerAdmin AdminPassword "$WEBADMIN_PASSWORD"
    fi
    echo "WebAdmin credentials configured in: $file"
  done
  echo "WebAdmin configured."
  echo "WebAdmin URL: http://SERVER-IP:$WEBADMIN_PORT/ServerAdmin/"
else
  ini_set "$INI_PATH" UWeb.WebServer bEnabled False
  echo "WebAdmin disabled."
fi

# Apply staged edits only while the engine is stopped.
ENABLE_NEXGEN_WEBADMIN="${ENABLE_NEXGEN_WEBADMIN:-false}"
export ENABLE_NEXGEN_WEBADMIN
if [ "$ENABLE_WEBADMIN" != true ]; then ENABLE_NEXGEN_WEBADMIN=false; fi
if [ "$ENABLE_NEXGEN_WEBADMIN" = true ]; then
  if [ "$WEBADMIN_PASSWORD" = admin ] || [ "$WEBADMIN_PASSWORD" = change-me ]; then
    echo "WARNING: Configuration editor requires a non-default password"
    ENABLE_NEXGEN_WEBADMIN=false
  fi
fi
if [ "$ENABLE_NEXGEN_WEBADMIN" = true ]; then
  if ! python3 /opt/webadmin-config.py apply --system "$SYSTEM_DIR" --ini "$SERVER_INI"; then
    echo "WARNING: Staged settings could not be applied; pending changes retained"
  fi
fi
if [ "$ENABLE_WEBADMIN" = true ] && [ "$WEBADMIN_BACKEND" = tactical-ops ]; then
  template_args=()
  if [ "$ENABLE_NEXGEN_WEBADMIN" = true ]; then template_args+=(--enabled); fi
  if ! python3 /opt/webadmin-config.py templates --system "$SYSTEM_DIR" "${template_args[@]}"; then
    echo "WARNING: Native template recovery failed"
  fi
fi

# Apply the selected presentation-only theme before the engine starts.
WEBADMIN_THEME="${WEBADMIN_THEME:-classic}"
if [ "$ENABLE_NEXGEN_WEBADMIN" = true ] && [ -f "$SYSTEM_DIR/.webadmin-selected-theme" ] && [ ! -L "$SYSTEM_DIR/.webadmin-selected-theme" ]; then
  WEBADMIN_THEME=$(cat "$SYSTEM_DIR/.webadmin-selected-theme")
fi
export WEBADMIN_THEME WEBADMIN_PORT WEBADMIN_USER WEBADMIN_PASSWORD
case "$WEBADMIN_THEME" in
  classic|tactical-ops|military|dark) ;;
  *) echo "WARNING: Unknown WEBADMIN_THEME; using classic"; WEBADMIN_THEME=classic ;;
esac
if [ "$WEBADMIN_THEME" != classic ] || [ -f /server/.webadmin-theme/manifest.json ]; then
  if ! python3 /opt/webadmin-theme.py --root /server "$WEBADMIN_THEME"; then
    echo "WARNING: WebAdmin theme could not be applied; starting game server anyway."
  fi
fi

cd "${SYSTEM_DIR}"

chmod +x ./ucc-bin || true

echo "Starting server..."
echo "./ucc-bin server \"${MAP}?game=${GAME}${EXTRA_PARAMS}\" ini=\"${SERVER_INI}\" -nohomedir"

launch_server() {
  if [ "$ENABLE_NEXGEN_WEBADMIN" = true ]; then
    exec "$@" python3 /opt/server-supervisor.py "$SYSTEM_DIR" "$SERVER_INI" ./ucc-bin server "${MAP}?game=${GAME}${EXTRA_PARAMS}" ini="${SERVER_INI}" -nohomedir
  fi
  unset WEBADMIN_USER WEBADMIN_PASSWORD
  exec "$@" ./ucc-bin server "${MAP}?game=${GAME}${EXTRA_PARAMS}" ini="${SERVER_INI}" -nohomedir
}
if [ "$PUID" != 0 ] || [ "$PGID" != 0 ]; then
  if [ "$(id -u)" != 0 ]; then
    echo "ERROR: PUID/PGID switching requires root at startup"; exit 1
  fi
  # A real passwd/group entry helps older engines resolve the runtime user.
  if ! getent group "$PGID" >/dev/null; then
    groupadd -g "$PGID" "to-gid-$PGID"
  fi
  if ! getent passwd "$PUID" >/dev/null; then
    useradd -M -u "$PUID" -g "$PGID" -d /server -s /usr/sbin/nologin "to-uid-$PUID"
  fi
  runtime_user=$(getent passwd "$PUID" | cut -d: -f1)
  export HOME=/server USER="$runtime_user" LOGNAME="$runtime_user"
  # Opt-in ownership migration; never chmod all game files.
  find /server -xdev \( ! -uid "$PUID" -o ! -gid "$PGID" \) -exec chown -h "$PUID:$PGID" {} +
  launch_server setpriv --reuid "$PUID" --regid "$PGID" --clear-groups
fi
launch_server
