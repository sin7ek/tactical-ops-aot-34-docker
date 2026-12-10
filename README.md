# Tactical Ops: Assault on Terror 3.4 — Dedicated Server Docker

[![Docker Hub build](https://github.com/sin7ek/tactical-ops-aot-34-docker/actions/workflows/dockerhub.yml/badge.svg)](https://github.com/sin7ek/tactical-ops-aot-34-docker/actions/workflows/dockerhub.yml) [Docker Hub](https://hub.docker.com/r/sin7ek/tactical-ops-aot-34-docker) · [Report an issue](https://github.com/sin7ek/tactical-ops-aot-34-docker/issues)

Host your own classic Tactical Ops 3.4 multiplayer server without manually installing Linux game dependencies. Designed for **Docker Compose, Portainer and Unraid** on x86-64 (AMD64) hosts.

The default server pack includes Unreal Engine v469d, TOST 4.2.4.0, Nexgen 1.13 and ACE 1.2e. The game files are downloaded from the Tactical Ops Archive on first start, not distributed in this image.

## Quick start — Docker Compose

Install [Docker Engine and Compose](https://docs.docker.com/engine/install/) first. On a Linux Docker host:

1. Create a directory for this project: `mkdir -p ~/tacticalops34 && cd ~/tacticalops34`.
2. Save the example below as `docker-compose.yml` (or download [the example](docker-compose.yml)).
3. Replace `change-me` with a unique password. Change the host storage path if necessary. On Linux you may need sudo to create the directory or run Docker. On Unraid use `/mnt/user/appdata/tacticalops34/server` instead of `/opt/tacticalops34/server`.
4. Run `docker compose up -d` from the directory containing the file.
5. Follow the first-run download and server startup with `docker compose logs -f` (Ctrl+C exits the log viewer, not the server).

```yaml
services:
  tactical-ops-aot-34-docker:
    image: sin7ek/tactical-ops-aot-34-docker:latest
    container_name: tactical-ops-aot-34-docker
    restart: unless-stopped
    environment:
      MAP: "TO-Blister"
      ENABLE_WEBADMIN: "true"
      WEBADMIN_USER: "admin"
      # Change before starting. Use $$ for a literal dollar in Compose.
      WEBADMIN_PASSWORD: "change-me"
      WEBADMIN_PORT: "5080"
      # Optional: match the owner of your server files.
      # PUID: "1000"
      # PGID: "1000"
      UMASK: "022"
    volumes:
      # Absolute host path; change for your system (Unraid example below).
      - /opt/tacticalops34/server:/server:rw
    ports:
      - "7777-7779:7777-7779/udp"
      - "6665:6665/udp"
      - "5080:5080/tcp"
```

The left side of the volume mapping is the directory on your Docker host; the right side must remain `/server`. Game files, maps and settings persist here across container updates. The initial download is approximately 355 MB; allow additional disk space for extraction and custom maps.

Open **http://YOUR-SERVER-IP:5080/ServerAdmin/** in your browser and log in using your chosen credentials. Replace YOUR-SERVER-IP with the Docker host's LAN IP, not the container name. Connect in Tactical Ops using the same IP and UDP game port 7777.

## Portainer — no command line needed

1. Open Portainer, select your Docker environment, then **Stacks → Add stack**.
2. Name the stack `tacticalops34`; choose the Web editor.
3. Paste the Compose example above. Set an absolute host storage path and your own password.
4. Choose Deploy the stack. Open the container logs to monitor installation.
5. Open WebAdmin at the host IP and port above.

To update settings, edit the stack and redeploy/recreate the container. A restart alone cannot change environment variables. To update the image, select re-pull/redeploy as available in your Portainer version.

## Unraid — native Docker template

The [native XML template](templates/tactical-ops.xml) and [Community Apps profile](ca_profile.xml) are included. Public Apps catalog availability depends on Unraid's submission/approval process.

Before catalog publication, install the template manually from an Unraid terminal:

```bash
mkdir -p /boot/config/plugins/dockerMan/templates-user
curl -fL https://raw.githubusercontent.com/sin7ek/tactical-ops-aot-34-docker/main/templates/tactical-ops.xml -o /boot/config/plugins/dockerMan/templates-user/my-tactical-ops.xml
```

Open **Docker → Add Container**, select the Tactical Ops template from the dropdown, set your password and storage path, and click Apply. It defaults to bridge networking and UID 99/GID 100 (Unraid nobody/users); verify these match your host. For an existing installation select the existing /server host path, not a new empty directory. Back up files first if enabling ownership migration. Do not run two containers against the same directory.

Once listed in Community Apps, simply search for Tactical Ops in the **Apps** tab and click Install.

### Unraid with a dedicated LAN IP (optional)

Advanced users can use the native Docker template with a custom network or Compose. Replace the Compose volume and ports blocks with the following volume and network entries, and add the top-level networks block. Leave the environment and other settings unchanged.

```yaml
    volumes:
      - /mnt/user/appdata/tacticalops34/server:/server:rw
    networks:
      br0:
        ipv4_address: 192.168.1.100

networks:
  br0:
    external: true
```

Choose an unused IP on your own subnet. Published ports are generally unnecessary with a dedicated LAN IP. Open WebAdmin at that IP. Unraid host-to-container connectivity depends on your custom network settings.

## Configuration reference

All environment values are strings in Compose. Defaults below apply if omitted.

| Variable | Default | Description |
|---|---|---|
| MAP | TO-Blister | Starting map without extension |
| GAME | s_SWAT.s_SWATGame | Game type |
| SERVER_INI | TacticalOps-Server.ini | Active INI filename |
| SYSTEM_DIR | /server/System | Game System directory |
| SERVER_ZIP_URL | [Default pack](https://tactical-ops.eu/info-server-guide-download.php) | First-run download only |
| EXTRA_PARAMS | empty | Additional URL parameters appended to game type, e.g. ?mutator=... |
| ENABLE_WEBADMIN | false | true enables WebAdmin; false disables it |
| WEBADMIN_THEME | classic | classic, tactical-ops (blue/silver/red), military (olive), or dark (slate) |
| WEBADMIN_PORT | 5080 | Internal WebAdmin TCP port |
| WEBADMIN_USER | admin | WebAdmin username |
| WEBADMIN_PASSWORD | admin | Choose a strong unique password before enabling |
| PUID | 0 | Optional numeric runtime user ID |
| PGID | 0 | Optional numeric runtime group ID |
| UMASK | 022 | File creation permissions mask |

PUID/PGID default to the legacy root behavior for existing deployments. To opt in to non-root runtime, set both to your storage owner's numeric IDs (e.g. 1000/1000 on Linux or 99/100 on Unraid). The startup process needs root for ownership migration and changes ownership of mismatching files under /server; it does not recursively chmod the volume. Do not use this with shared unrelated data or read-only mounts. Changing the umask affects newly created files.

### Ports

| Port | Protocol | Purpose |
|---|---|---|
| 7777 | UDP | Game |
| 7778 | UDP | Query |
| 7779 | UDP | Additional query/uplink |
| 6665 | UDP | ACE (check the configured ACEPort) |
| 5080 | TCP | WebAdmin |

For bridge mode you can change the host-side WebAdmin port (e.g. 5081:5080) without changing WEBADMIN_PORT. If changing the internal port, update the mapping accordingly. WebAdmin uses plain HTTP: **never forward its port to the public Internet**. Use trusted LAN access or a VPN. Only forward necessary game ports if hosting publicly; set an independent in-game admin password in server settings.

### WebAdmin implementation

Tactical Ops requires a compatibility workaround: the container configures WebAdmin credentials in both System/Default.ini and the active server INI. Changes are scoped to [UTServerAdmin.UTServerAdmin], while the active [UWeb.WebServer] and WebServer actor are configured separately. The [Engine.GameInfo] admin password is not modified. The proven ucc-bin startup command and -nohomedir are retained. The environment is authoritative for WebAdmin on each enabled startup.

### Optional WebAdmin themes

Set `WEBADMIN_THEME: "tactical-ops"` (blue, silver and red), `"military"` (olive and sand) or `"dark"` (slate), then recreate the container. The theme manager runs before the engine starts and preserves template variables and existing form actions. Original files are saved in the persistent /server/.webadmin-theme directory. Select `classic` and recreate with the theme-capable image to restore the originals before downgrading. Keep a backup of your server data. Custom edits to managed templates cause a warning rather than being overwritten; the game server still starts. SemiWebAdmin is not themed.

Preview image: `sin7ek/tactical-ops-aot-34-docker:theme-preview`. This is a test build, not the stable release.

## Updates, backups and rollback

Stop the server before backing up its entire mounted data directory, especially System INIs, Maps and custom packages. Updating the container does not update the downloaded game pack or erase your server files.

```bash
docker compose pull
docker compose up -d --force-recreate
```

On Unraid use Check for Updates and Apply Update. On Portainer re-pull and redeploy. Use a published version tag (e.g. `v1.1.0`) or unique `build-...` tag from Docker Hub instead of latest to pin a known build. The `sha-...` tag identifies the source commit and can be refreshed by weekly rebuilds. Restore a matching data backup when necessary; changing the image alone does not undo INI edits.

## Troubleshooting

- **Still logging in with admin/admin:** inspect the running container environment (do not print your password), recreate it after editing settings, and check startup logs for WebAdmin credential configuration in both INIs. Try a private browser window to avoid cached HTTP authentication.
- **No WebAdmin connection:** verify ENABLE_WEBADMIN=true, the host/container TCP mapping, firewall and /ServerAdmin/ path. Do not publish it to the Internet.
- **Permission denied:** confirm the mounted directory is writable and PUID/PGID match the host; review logs before changing permissions.
- **ACE FileList download failed:** investigate the URL and DNS/TLS/network connectivity from inside the container; check ACE logs under /server/ACE/Logs and consult the [server configuration guide](https://tactical-ops.eu/info-server-setup-configuration.php). Do not disable anti-cheat as a workaround. Exact cause may differ by installation.
- **GetRandomMap() failed for List 1:** inspect MapVoteULv2_4.ini, MapListTemp.ini and installed .unr maps. The [server pack guide](https://tactical-ops.eu/info-server-guide-download.php) explains how to log in as main admin, open !vote and use Admin → Reload Maps to regenerate the list. Back up before editing and verify the configured map list/gametype. Do not automatically replace custom map rotations.
- **Windows mouse/DPI issues:** set high DPI scaling override to Application in TacticalOps.exe compatibility settings.

## Development and support

Build locally with `docker build -t tacticalops:local .`. Run `bash tests/webadmin.sh` to exercise startup using a fake engine and isolated INI fixtures; this does not replace a real game server test. CI runs startup tests, validates Compose and XML, smoke-tests the actual non-root AMD64 container with a fake engine, and rebuilds the image weekly with current Debian packages. Only the tested image is pushed. Maintainers can bump VERSION to publish a new GitHub release and Docker version tag on the next main push.

Report wrapper issues on [GitHub](https://github.com/sin7ek/tactical-ops-aot-34-docker/issues). For game-specific support, see the [Tactical Ops Archive](https://tactical-ops.eu/) and its community.

## License and credits

MIT applies only to this Docker wrapper, scripts and documentation. No Tactical Ops or Unreal Tournament game files are bundled. Users are responsible for complying with applicable game licenses and download terms. Thanks to the Tactical Ops community and ich777's UT99 Docker project for inspiration.

### Experimental native WebAdmin backend

Set `WEBADMIN_BACKEND: "tactical-ops"` to select `s_SWAT.TOServerAdmin` instead of the default `ut99` backend. Credentials are configured in both INIs for compatibility. Native engine behavior and templates require real-server testing. To roll back, set `WEBADMIN_BACKEND: "ut99"` and recreate the container. No server pack upgrade is performed. Keep WebAdmin on a trusted LAN.

### Experimental configuration editor

Enable with `ENABLE_NEXGEN_WEBADMIN: "true"` alongside enabled WebAdmin and a non-default password. Open http://SERVER-IP:5081/nexgen (publish TCP 5081 for bridge networking). Uses the same WebAdmin credentials; HTTP is unencrypted, so restrict to a trusted LAN. The editor stages changes to existing allowlisted Nexgen and TO INI keys. Restart the **container**, not only the map, to apply them; the previous INI files are backed up. No live engine updates are promised. TOST and Nexgen may still override some gameplay values. Missing native TO rules/settings templates receive links to the companion editor, not reconstructed original forms. Existing templates are never overwritten. The original TO templates can be installed from a matching licensed game installation; remove the generated fallback files first. The sidebar link is available in modern themes. No game pack or ACE upgrade is performed.

The companion editor now offers **Appearance** with all four themes, a Back to WebAdmin link, and a confirmed **Restart container** action. Theme selection persists in System/.webadmin-selected-theme and overrides WEBADMIN_THEME while the editor is enabled. To return to the environment default, remove that file while stopped. Restart requires the Docker restart policy `unless-stopped` or `always`; all players are disconnected, only saved changes are applied, and no Docker socket is mounted. The supervisor requests normal engine termination and exits so Docker can restart the container. If Docker does not restart automatically, start it in Portainer. The editor remains LAN-only and uses authenticated, CSRF-protected POST requests.
