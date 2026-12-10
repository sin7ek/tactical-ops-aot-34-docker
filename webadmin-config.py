#!/usr/bin/env python3
"""LAN-only companion admin. Stage allowlisted INI changes, apply before engine starts."""
import argparse
import base64
import hashlib
import hmac
import html
import json
import os
from pathlib import Path
import re
import secrets
import stat
import signal
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs

PAGES = {'nexgen': 'Nexgen Configuration', 'rules': 'Game Rules', 'gameplay': 'Gameplay Settings'}
RULES = {'bforcerespawn': 'Force respawn', 'roundlimit': 'Round limit', 'roundduration': 'Round duration',
         'timelimit': 'Map time limit', 'maxteamsize': 'Maximum team size', 'fraglimit': 'Frag limit'}
GAMEPLAY = {'benableballistics': 'Ballistics', 'breducesfx': 'Reduce effects',
            'bdisablerealdamages': 'Disable real damage', 'bdisableidlemanager': 'Disable idle manager',
            'bmirrordamage': 'Mirror damage', 'bexplosionff': 'Explosion friendly fire',
            'ballowghostcam': 'Ghost camera', 'friendlyfirescale': 'Friendly fire scale',
            'ballowbehindview': 'Behind view'}
IDENTITY = {'servername': 'Server name', 'shortname': 'Short name', 'adminname': 'Admin name',
            'adminemail': 'Admin email', 'welcomemessage': 'Welcome message'}
THEMES = ('tactical-ops', 'military', 'dark', 'classic')
THEME_FILE = '.webadmin-selected-theme'
STATE = '.webadmin-pending.json'

def selected_theme(system):
    path = system/THEME_FILE
    value = path.read_text().strip() if path.is_file() and not path.is_symlink() else os.environ.get('WEBADMIN_THEME','classic')
    return value if value in THEMES else 'classic'

def change_theme(system, value):
    if value not in THEMES:
        raise ValueError('Unknown theme')
    if (system/THEME_FILE).is_symlink():
        raise ValueError('Refusing theme symlink')
    subprocess.run([sys.executable, '/opt/webadmin-theme.py', '--root', str(system.parent), value], check=True)
    atomic(system/THEME_FILE,value.encode('ascii'))

def webadmin_url(host, port):
    # Reject userinfo, paths and unexpected Host header characters.
    if not re.fullmatch(r'(?:[A-Za-z0-9.-]+|\[[0-9A-Fa-f:]+\])(?::[0-9]{1,5})?', host):
        return ''
    name = host.split(']')[0]+']' if host.startswith('[') else host.split(':')[0]
    if not re.fullmatch(r'[0-9]{1,5}', str(port)) or not 1<=int(port)<=65535:
        return ''
    return 'http://'+name+':'+str(port)+'/ServerAdmin/'

SECTION = re.compile(r'^\s*\[([^\]]+)\]\s*$')
KEY = re.compile(r'^([A-Za-z][A-Za-z0-9_]*(?:\[\d+\])?)\s*=(.*)$')
def read_ini(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError('INI unavailable: '+path.name)
    return path.read_bytes().decode('latin-1')

def fields(system, ini, page):
    path = system/('Nexgen.ini' if page == 'nexgen' else ini)
    data = read_ini(path)
    rows = []
    section = ''
    for i, line in enumerate(data.splitlines()):
        m = SECTION.fullmatch(line)
        if m:
            section = m.group(1).lower()
            continue
        m = KEY.fullmatch(line)
        if not m:
            continue
        key, value = m.groups()
        k = key.lower()
        if page == 'nexgen':
            if not section.startswith('nexgen'):
                continue
            label = IDENTITY.get(k)
            if re.fullmatch(r'motd(?:line)?(?:\d+|\[\d+\])', k):
                label = key
            if k == 'motd':
                label = 'Message of the day'
        else:
            if section != 's_swat.s_swatgame':
                continue
            label = (RULES if page == 'rules' else GAMEPLAY).get(k)
        if label:
            rows.append((section+'|'+k, label, value, i, key))
    ids = [r[0] for r in rows]
    if len(set(ids)) != len(ids):
        raise ValueError('Duplicate editable INI keys; refusing ambiguous edit')
    if not rows:
        raise ValueError('No supported settings found in '+path.name)
    return path, data, rows

def validate(page, key, value):
    if not isinstance(value, str) or len(value) > 250 or any(ord(c)<32 or ord(c)>255 for c in value):
        raise ValueError('Invalid value (single-line Latin-1 text, max 250 characters)')
    if page != 'nexgen':
        k = key.split('|')[-1]
        if k.startswith('b') and value not in ('True', 'False'):
            raise ValueError('Expected True or False')
        if not k.startswith('b'):
            if k == 'friendlyfirescale':
                if not re.fullmatch(r'\d{1,2}(?:\.\d{1,6})?', value) or not 0 <= float(value) <= 10:
                    raise ValueError('Invalid friendly fire scale')
            elif not re.fullmatch(r'\d{1,5}', value):
                raise ValueError('Expected nonnegative integer')
    return value

def atomic(path, data, mode=0o600):
    if path.is_symlink():
        raise ValueError('Refusing symlink')
    info = path.stat() if path.exists() else None
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(data)
        os.chmod(tmp, stat.S_IMODE(info.st_mode) if info else mode)
        if info and os.geteuid() == 0:
            os.chown(tmp, info.st_uid, info.st_gid)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def pending(system):
    path = system/STATE
    if path.is_symlink():
        raise ValueError('Refusing symlink')
    return json.loads(path.read_text()) if path.exists() else {}

def stage(system, ini, page, changes):
    _, _, rows = fields(system, ini, page)
    allowed = {r[0]:r[2] for r in rows}
    if not changes or not set(changes) <= set(allowed):
        raise ValueError('Unknown settings')
    state = pending(system)
    update = dict(state.get(page, {}))
    for k,v in changes.items():
        v = validate(page,k,v)
        if v == allowed[k]:
            update.pop(k,None)
        else:
            update[k] = v
    if update:
        state[page] = update
    else:
        state.pop(page,None)
    atomic(system/STATE,json.dumps(state).encode())

def apply(system, ini):
    state = pending(system)
    if not state:
        return
    if not set(state) <= set(PAGES):
        raise ValueError('Unknown staged page')
    plans = {}
    for page, changes in state.items():
        path,data,rows = fields(system,ini,page)
        lookup = {r[0]:r for r in rows}
        if not set(changes) <= set(lookup):
            raise ValueError('Staged settings no longer present')
        lines = plans.setdefault(path, data.splitlines(keepends=True))
        for k,v in changes.items():
            validate(page,k,v)
            _,_,_,i,key = lookup[k]
            ending = '\r\n' if lines[i].endswith('\r\n') else '\n' if lines[i].endswith('\n') else ''
            lines[i] = key+'='+v+ending
    for path, lines in plans.items():
        # Keep a snapshot of the pre-change file, including private permissions.
        backup = path.with_name(path.name+'.webadmin-backup')
        atomic(backup,path.read_bytes())
        atomic(path,''.join(lines).encode('latin-1'))
    (system/STATE).unlink()
    print('Applied staged WebAdmin settings (Nexgen / Tactical Ops)')

def install_templates(web, port, enabled):
    """Supply honest fallback pages only if originals are missing. Never overwrite originals."""
    if not web.is_dir():
        return
    for filename,page in [('TO_defaults_rules.uhtm','rules'),('TO_defaults_settings.uhtm','gameplay')]:
        target = web/filename
        if target.exists() or target.is_symlink():
            continue
        matches = [p for p in web.iterdir() if p.name.lower()==filename.lower() and p.is_file() and not p.is_symlink()]
        if len(matches)==1:
            atomic(target,matches[0].read_bytes(),0o644)
            print('Recovered case-mismatched '+filename)
            continue
        if not enabled:
            continue
        # The original UnrealScript handler can render this static page without substitutions.
        body = ('<!-- #include file="inc/header.inc" -->\n'
                '<h2>'+PAGES[page]+'</h2><p>The original Tactical Ops template is missing. '
                'Use the Docker configuration editor below. Settings take effect after a server restart.</p>'
                '<p><a id="editor" target="_blank" rel="noopener">Open configuration editor</a></p>'
                '<script>document.getElementById("editor").href="http://"+location.hostname+":'+str(port)+'/'+page+'";</script>'
                '\n<!-- #include file="inc/footer.inc" -->\n')
        atomic(target,body.encode('ascii'),0o644)
        print('Installed fallback link for '+filename)

def serve(system, ini, port, user, password):
    if not user or password in ('','admin','change-me'):
        raise ValueError('Set a non-default WebAdmin password before enabling configuration editor')
    auth = ('Basic '+base64.b64encode((user+':'+password).encode()).decode()).encode()
    csrf = secrets.token_urlsafe(32)
    supervisor = os.environ.get('WEBADMIN_SUPERVISOR_PID','')
    can_restart = supervisor.isdecimal() and int(supervisor)==os.getppid()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass
        def authorized(self):
            if hmac.compare_digest(self.headers.get('Authorization','').encode(),auth):
                return True
            self.send_response(401)
            self.send_header('WWW-Authenticate','Basic realm="Tactical Ops Configuration"')
            self.send_header('Cache-Control','no-store')
            self.end_headers()
            return False
        def reply(self,status,body):
            raw = body.encode()
            self.send_response(status)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('X-Frame-Options','DENY')
            self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")
            self.send_header('Content-Length',str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        def render(self,page,message='',status=200):
            esc = html.escape
            links = ' '.join('<a href="/'+p+'"'+(' aria-current="page"' if p==page else '')+'>'+t+'</a>' for p,t in PAGES.items())
            back = webadmin_url(self.headers.get('Host',''),os.environ.get('WEBADMIN_PORT','5080'))
            if back:
                links = '<a href="'+esc(back,quote=True)+'">Back to WebAdmin</a> '+links
            links += ' <a href="/appearance"'+(' aria-current="page"' if page=='appearance' else '')+'>Appearance</a>'
            title = 'Appearance' if page=='appearance' else PAGES[page]
            theme = selected_theme(system)
            body = '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Tactical Ops Configuration</title><style>body{background:#10151d;color:#e1e5eb;font:16px system-ui;max-width:850px;margin:32px auto;padding:16px}nav,form{background:#182638;padding:20px;border:1px solid #364b61;border-radius:6px}a{color:#dce5ef;margin-right:18px}h1{border-left:4px solid #b92b39;padding-left:12px}label{display:grid;grid-template-columns:1fr 2fr;gap:12px;margin:12px 0;align-items:center}input,select,button{background:#10151d;color:#e1e5eb;border:1px solid #364b61;padding:10px;font:inherit;min-width:0}button{background:#274665;cursor:pointer}small{color:#a5b8ca}</style><h1>TACTICAL OPS / Configuration</h1><nav>'+links+'</nav><h2>'+title+'</h2><p>'+esc(message)+'</p>'
            palettes = {
                'military': ('#141814','#20261f','#434d3b','#e0e4d9','#d3bd85','#414e36','#a5af9c'),
                'dark': ('#12161b','#1e252d','#404e5c','#e3e9ee','#97b9d8','#354a5c','#a5b1bf'),
                'classic': ('#000000','#226474','#397b8b','#ffffff','#33cc66','#226474','#cccccc'),
            }
            if theme in palettes:
                for old,new in zip(('#10151d','#182638','#364b61','#e1e5eb','#dce5ef','#274665','#a5b8ca'),palettes[theme]):
                    body = body.replace(old,new)
            body = body.replace('</style>','nav{display:flex;flex-wrap:wrap;gap:12px}nav a{margin:0;padding:5px 8px}nav a[aria-current=page]{outline:1px solid currentColor;border-radius:4px}form+form{margin-top:16px}button{border-radius:4px} .restart{border-color:#b92b39} @media(max-width:600px){label{grid-template-columns:1fr}}</style>')
            if page == 'appearance':
                options = ''.join('<option value="'+t+'"'+(' selected' if t==theme else '')+'>'+t+'</option>' for t in THEMES)
                body += '<form method="post"><input type="hidden" name="csrf" value="'+csrf+'"><label>WebAdmin theme<select name="theme">'+options+'</select></label><button>Apply theme</button></form><p>Saved in the persistent server directory. Refresh the original WebAdmin to see the change. Classic removes the modern sidebar link; this editor remains available on port 5081.</p>'
                self.reply(status,body+self.restart_form())
                return
            try:
                _,_,rows = fields(system,ini,page)
                staged = pending(system).get(page,{})
                body += '<p>Changes are staged, not applied live. Restart the Docker container to activate them. TOST/Nexgen may override game rules.</p><form method="post"><input type="hidden" name="csrf" value="'+csrf+'">'
                for key,label,value,_,_ in rows:
                    val = staged.get(key,value)
                    if page!='nexgen' and key.split('|')[-1].startswith('b'):
                        control = '<select name="'+esc(key)+'">'+''.join('<option'+(' selected' if v.lower()==val.lower() else '')+'>'+v+'</option>' for v in ('True','False'))+'</select>'
                    else:
                        control = '<input name="'+esc(key)+'" value="'+esc(val,quote=True)+'" maxlength="250">'
                    body += '<label><span>'+esc(label)+'</span>'+control+'</label>'
                body += '<button>Save for next restart</button></form><p><small>'+('Pending changes exist.' if staged else 'No staged changes on this page.')+'</small></p>'
            except (OSError,ValueError) as e:
                body += '<p>'+esc(str(e))+'</p>'
            self.reply(status,body+self.restart_form())
        def restart_form(self):
            if not can_restart:
                return ''
            return '<form method="post" action="/restart" class="restart"><input type="hidden" name="csrf" value="'+csrf+'"><label><span>Disconnect all players and apply saved changes</span><input type="checkbox" name="confirm" value="yes" required></label><button>Restart container</button><p><small>Requires Docker restart: unless-stopped or always. Unsaved fields are not applied.</small></p></form>'
        def do_GET(self):
            if not self.authorized():
                return
            page = self.path.strip('/') or 'nexgen'
            if page not in PAGES and page != 'appearance':
                self.reply(404,'Not found')
                return
            self.render(page)
        def do_POST(self):
            if not self.authorized():
                return
            page = self.path.strip('/')
            if page not in PAGES and page not in ('appearance','restart'):
                self.reply(404,'Not found')
                return
            try:
                n = int(self.headers.get('Content-Length','0'))
                if not 0<n<=32768 or self.headers.get_content_type()!='application/x-www-form-urlencoded':
                    raise ValueError('Invalid request')
                form = parse_qs(self.rfile.read(n).decode(),keep_blank_values=True,max_num_fields=100)
                if form.pop('csrf',[]) != [csrf] or any(len(v)!=1 for v in form.values()):
                    raise ValueError('Invalid form token')
                if page == 'restart':
                    if not can_restart or form != {'confirm':['yes']}:
                        raise ValueError('Restart unavailable or not confirmed')
                    self.reply(200,'<!doctype html><meta charset="utf-8"><h1>Restart requested</h1><p>Reconnect to WebAdmin after Docker restarts the server. All players will be disconnected.</p><p><a href="/nexgen">Return to configuration editor</a></p>')
                    self.wfile.flush()
                    os.kill(int(supervisor),signal.SIGUSR1)
                    return
                if page == 'appearance':
                    if set(form) != {'theme'}:
                        raise ValueError('Invalid theme selection')
                    change_theme(system,form['theme'][0])
                    self.render(page,'Theme saved. Refresh WebAdmin.')
                    return
                stage(system,ini,page,{k:v[0] for k,v in form.items()})
                self.render(page,'Saved for next container restart.')
            except (OSError,ValueError,subprocess.CalledProcessError) as e:
                self.render('nexgen' if page=='restart' else page,str(e),400)
    print('LAN configuration editor listening on port '+str(port),flush=True)
    HTTPServer(('0.0.0.0',port),Handler).serve_forever()

if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['apply','templates','serve'])
    p.add_argument('--system',type=Path,default=Path('/server/System'))
    p.add_argument('--ini',default='TacticalOps-Server.ini')
    p.add_argument('--port',type=int,default=5081)
    p.add_argument('--enabled',action='store_true')
    a=p.parse_args()
    try:
        if a.action=='apply':
            apply(a.system,a.ini)
        elif a.action=='templates':
            install_templates(a.system.parent/'Web',a.port,a.enabled)
        else:
            serve(a.system,a.ini,a.port,os.environ.get('WEBADMIN_USER',''),os.environ.get('WEBADMIN_PASSWORD',''))
    except (OSError,ValueError,KeyError) as exc:
        p.exit(1,'Configuration editor: '+str(exc)+'\n')
