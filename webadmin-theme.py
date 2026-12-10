#!/usr/bin/env python3
"""Reversible presentation-only patch of locally installed WebAdmin templates."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile

FILES = ('inc/header.inc', 'menu.uhtm', 'current.uhtm', 'root.uhtm',
         'current_console_log.uhtm', 'current_console_send.uhtm',
         'current_menu.uhtm', 'defaults_menu.uhtm', 'inc/menu_footer.inc')
PALETTES = {
    'tactical-ops': dict(bg='#10151d', panel='#182638', raised='#1d3046', line='#364b61',
                         text='#e1e5eb', muted='#a5b8ca', accent='#dce5ef',
                         button='#274665', hover='#365b80', ink='#f2f6fa'),
    'military': dict(bg='#141814', panel='#20261f', raised='#293228', line='#434d3b',
                         text='#e0e4d9', muted='#a5af9c', accent='#d3bd85',
                         button='#414e36', hover='#526440', ink='#f3ecd9'),
    'dark': dict(bg='#12161b', panel='#1e252d', raised='#29333d', line='#404e5c',
                 text='#e3e9ee', muted='#a5b1bf', accent='#97b9d8',
                 button='#354a5c', hover='#465f75', ink='#eef5ff'),
}
CSS = '''
:root { color-scheme: dark; --bg: @bg; --panel: @panel; --raised: @raised; --line: @line; --text: @text; --muted: @muted; --accent: @accent; --button: @button; --hover: @hover; --ink: @ink; }
* { box-sizing: border-box; }
html { background: var(--bg); }
body { background: var(--bg) !important; color: var(--text) !important; font: 14px/1.5 system-ui, -apple-system, "Segoe UI", Arial, sans-serif; margin: 8px; }
a:link, a:visited { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
a:focus-visible, button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
body > menu, body > header, body > article, body > #top { font-family: inherit !important; border-radius: 6px !important; background: var(--panel) !important; }
body > menu { border: 1px solid var(--line); padding: 8px !important; margin: 0; }
menu #area { color: var(--muted) !important; margin-left: 8px !important; font-size: 11px; text-transform: uppercase; letter-spacing: 1.6px; }
menu #inner { background: transparent !important; padding: 5px !important; }
menu #inner > span { display: block; padding: 5px 8px; border-left: 2px solid var(--line); }
menu #inner > span + br { display: none; }
menu #inner a { display: inline-block; font-size: 13px; font-weight: 600; }
menu #inner > span:hover { background: var(--raised); border-color: var(--accent); }
body > header { border: 1px solid var(--line); }
#header-inner { background: transparent !important; color: var(--muted); font: 600 12px/1.5 system-ui, sans-serif; text-transform: uppercase; letter-spacing: 1.4px; padding: 4px 8px !important; }
body > #top { margin: 10px 0; border: 1px solid var(--line); }
#top:before, #top:after, #top #area:before, #top #bugs:after { display: none !important; }
#top #area { background: transparent !important; color: var(--accent) !important; border-radius: 0 !important; margin-right: 100px !important; font-size: 20px; line-height: 1.4; padding: 10px 14px !important; }
#top #bugs { padding-right: 12px !important; }
article { border: 1px solid var(--line); color: var(--text) !important; padding: 12px 12px 30px !important; overflow: auto !important; }
article #inner { background: var(--raised) !important; padding: 16px !important; border-radius: 4px !important; overflow-x: auto; }
#credits { background: transparent !important; color: var(--muted); right: 12px !important; }
label { font-weight: 600; color: var(--muted); }
input, select, textarea, button { font: inherit; max-width: 100%; }
input:not([type]), input[type=text], input[type=password], input[type=number], select, textarea { background: var(--bg); color: var(--text); border: 1px solid var(--line); border-radius: 4px; padding: 6px 9px; margin: 3px 0; }
input[type=submit], input[type=button], button { background: var(--button); color: var(--ink); border: 1px solid var(--line); border-radius: 4px; padding: 6px 12px; margin: 3px 0; cursor: pointer; font-weight: 600; }
input[type=submit]:hover, input[type=button]:hover, button:hover { background: var(--hover); }
input[type=checkbox], input[type=radio] { accent-color: var(--accent); }
table { border-collapse: collapse; }
article table { max-width: 100% !important; }
article td, article th { padding: 7px 8px; border-bottom: 1px solid var(--line); }
article th { color: var(--accent); text-align: left; }
article iframe { background: var(--bg); border: 1px solid var(--line); border-radius: 4px; }
@media (max-width: 520px) { body { margin: 5px; } article { padding: 6px 6px 30px !important; } article #inner { padding: 9px !important; } #top #area { font-size: 16px; } }
'''
MENU_CSS = '''
header { display: flex; align-items: center; justify-content: space-between; gap: 14px; height: 76px !important; padding: 10px 20px; overflow: visible !important; border-left: 4px solid var(--accent) !important; }
header > * { position: static !important; }
#to-brand { min-width: 0; display: flex; align-items: center; gap: 12px; }
#to-brand .to-mark { flex: 0 0 auto; display: grid; place-items: center; width: 48px; height: 48px; border: 1px solid var(--accent); background: var(--raised); color: var(--accent); font: 900 italic 22px/1 system-ui, sans-serif; clip-path: polygon(0 0, 100% 0, 100% 75%, 75% 100%, 0 100%); }
#to-brand strong { display: block; color: var(--accent); font: 900 italic 30px/1 system-ui, sans-serif; letter-spacing: 1.2px; }
#to-brand small { display: block; color: var(--muted); font: 600 10px/1.5 system-ui, sans-serif; letter-spacing: 2.8px; margin-top: 5px; }
#title { display: none !important; }
#menu { display: flex; align-items: center; flex-wrap: wrap; justify-content: flex-end; gap: 6px; background: transparent !important; border: 0 !important; padding: 0 !important; color: var(--muted) !important; font: 600 12px/1.5 system-ui, sans-serif; }
#menu > br, #menu > span:first-child { display: none; }
#menu > span { white-space: nowrap; }
#menu a { display: inline-block; padding: 8px 12px; background: var(--raised); border: 1px solid var(--line); border-radius: 4px; }
@media (max-width: 620px) { header { padding: 10px !important; gap: 5px; } #to-brand strong { font-size: 21px; } #to-brand .to-mark { width: 34px; height: 34px; font-size: 16px; } #to-brand small { font-size: 8px; letter-spacing: 1px; } #menu a { padding: 5px 7px; } }
'''
TO_CSS = '''
header { background: linear-gradient(110deg, #182638, #203b59, #182638) !important; border-left-color: #b92b39 !important; }
#to-brand strong { color: #e1e5eb; font-style: normal; letter-spacing: 2px; }
#to-brand small { color: #ef8290; }
#to-brand .to-mark { border-color: #8299b0; color: #e1e5eb; background: #10151d; }
'''
POLISH_CSS = '''
article .inl-mid { vertical-align: top; margin: 12px 5px 0 0; }
article .inl-mid:has(select[multiple]) { width: min(38%, 320px); }
article .inl-mid select[multiple] { display: block; width: 100% !important; height: 260px; }
article .inl-mid:has(input[name=AddMap]) { padding-top: 24px; text-align: center; }
article input[name=AddMap], article input[name=DelMap], article input[name=AddAllMap], article input[name=DelAllMap] { min-width: 46px; }
menu select[name=GameType] { width: 100% !important; }
menu input[name=GameTypeSet] { margin-left: 4px; }
@media (max-width: 520px) { article .inl-mid:has(select[multiple]) { width: 100%; } }

menu #inner a { display: block; padding: 2px 0; }
menu #inner a:focus-visible { background: var(--raised); }
menu input[name=Restart] { background: #38272e; border-color: #78414b; color: #f0c5ca; }
article input[type=text][size="40"], article input[type=text][size="50"], article input[type=text][size="60"] { width: min(460px, 100%); }
#credits { font-size: 11px; }
'''
FRAME_CSS = '''
html, body { margin: 0; background: @bg; }
#dmain { left: 238px; right: 0; top: 0; bottom: 0; }
#dindex { left: 0; width: 238px; top: 0; bottom: 0; }
@media (max-width: 800px) { #dindex { width: 100%; height: min(320px, 45vh); bottom: auto; overflow: visible; } #dindex:hover, #dindex:focus, #dindex:active { height: min(320px, 45vh); bottom: auto; } #dmain { left: 0; top: min(320px, 45vh); } }
'''
TOKENS = re.compile(rb'(?<!%)%[A-Za-z][A-Za-z0-9_]*%(?!%)')
BRAND = b'<div id="to-brand"><span class="to-mark" aria-hidden="true">TO</span><div><strong>TACTICAL OPS</strong><small>ASSAULT ON TERROR / SERVER ADMIN</small></div></div>'


def styled(css, palette):
    for key, value in palette.items():
        css = css.replace('@'+key, value)
    return css.replace('%', '%%').encode('ascii')


def insert_once(data, anchor, addition):
    if data.count(anchor) != 1:
        raise ValueError('unsupported template structure: '+repr(anchor))
    return data.replace(anchor, addition+anchor, 1)


def transform(name, data, theme):
    palette = PALETTES[theme]
    result = data
    if name == 'inc/header.inc':
        result = insert_once(data, b'</head>', b'<style>\n'+styled(CSS+POLISH_CSS, palette)+b'</style>\n')
    elif name == 'menu.uhtm':
        for id_ in (b'logo', b'left', b'right'):
            pattern = rb'<img\b[^>]*\bid="'+id_+rb'"[^>]*>'
            result, count = re.subn(pattern, BRAND if id_ == b'logo' else b'', result)
            if count != 1:
                raise ValueError('unsupported menu branding')
        result = insert_once(result, b'</style>', styled(MENU_CSS+(TO_CSS if theme == 'tactical-ops' else ''), palette))
        result = result.replace(b'>Current</a>', b'>Live Server</a>').replace(b'>Defaults</a>', b'>Configuration</a>').replace(b'&nbsp;\xc2\xab</span>', b'</span>').replace(b'&nbsp;\xab</span>', b'</span>')
    elif name == 'current.uhtm':
        result = insert_once(data, b'</style>', styled(FRAME_CSS, palette))
    elif name == 'root.uhtm':
        result = data.replace(b' - Remote Server Admin', b' - Tactical Ops WebAdmin')
        result = result.replace(b'id="main" scrolling="No"', b'id="main" scrolling="Auto"')
        result = result.replace(b'rows="115,*"', b'rows="95,*"')
    elif name == 'current_console_log.uhtm':
        result = data.replace(b'<!-- #include file="inc/header.inc" -->', b'<!-- #include file="inc/header.inc" -->\n<style>body { font: 12px/1.5 ui-monospace, Consolas, monospace; overflow-wrap: anywhere; }</style>', 1)
    elif name == 'current_console_send.uhtm':
        result = data.replace(b'background: #135565;', b'background: var(--bg);')
    elif name in ('current_menu.uhtm', 'defaults_menu.uhtm', 'inc/menu_footer.inc'):
        labels = {b'Player List': b'Players', b'Server Console': b'Console',
                  b'Map List': b'Map Rotation', b'Rules': b'Game Rules',
                  b'Settings': b'Gameplay Settings', b'Bots': b'Bot Settings',
                  b'Server': b'Server Settings', b'IP Bans/Accepts': b'IP Access Control',
                  b'MD5 Ignore': b'MD5 Exceptions'}
        for old, new in labels.items():
            result = result.replace(b'>'+old+b'</a>', b'>'+new+b'</a>')
        result = result.replace(b'\xc2\xbb&nbsp;', b'').replace(b'\xbb&nbsp;', b'')
        if name == 'defaults_menu.uhtm' and os.environ.get('ENABLE_NEXGEN_WEBADMIN') == 'true':
            anchor = b'<!-- #include file="inc/menu_footer.inc" -->'
            if anchor in result:
                link = b'<span><a id="nexgen-config" target="_blank" rel="noopener">Nexgen Configuration</a></span><script>document.getElementById("nexgen-config").href="http://"+location.hostname+":5081/nexgen";</script>\n'
                result = result.replace(anchor, link+anchor, 1)
    if TOKENS.findall(data) != TOKENS.findall(result):
        raise ValueError('Unreal template variables changed: '+name)
    return result


def digest(data):
    return hashlib.sha256(data).hexdigest()


def atomic_write(path, data, source=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.theme-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as out:
            out.write(data)
        if source is not None:
            os.chmod(temp, stat.S_IMODE(source.st_mode))
            if os.geteuid() == 0:
                os.chown(temp, source.st_uid, source.st_gid)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def apply(root, theme):
    web = root/'Web'
    state = root/'.webadmin-theme'
    manifest_path = state/'manifest.json'
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    if theme == 'classic' and not manifest:
        return
    plans = []
    names = FILES if theme != 'classic' else tuple(manifest)
    for name in names:
        if name not in FILES:
            raise ValueError('unknown managed template')
        path = web/name
        backup = state/'original'/name
        if path.is_symlink() or backup.is_symlink():
            raise ValueError('refusing symlink: '+name)
        current = path.read_bytes()
        entry = manifest.get(name)
        if entry:
            original = backup.read_bytes()
            if digest(original) != entry['original']:
                raise ValueError('original backup changed: '+name)
            if digest(current) not in (entry['original'], entry['applied'], entry.get('previous')):
                raise ValueError('template edited outside theme manager: '+name)
        else:
            original = current
            if backup.exists() and backup.read_bytes() != original:
                raise ValueError('existing backup differs: '+name)
        desired = original if theme == 'classic' else transform(name, original, theme)
        plans.append((name,path,backup,current,original,desired))
    for name,path,backup,current,original,desired in plans:
        if not backup.exists():
            atomic_write(backup, original, path.stat())
    pending = {name: {'original':digest(original), 'applied':digest(desired), 'previous':digest(current)} for name,path,backup,current,original,desired in plans}
    atomic_write(manifest_path, json.dumps(pending,indent=2).encode())
    for name,path,backup,current,original,desired in plans:
        if current != desired:
            atomic_write(path,desired,path.stat())
    for entry in pending.values():
        entry.pop('previous',None)
    atomic_write(manifest_path,json.dumps(pending,indent=2).encode())
    print('WebAdmin theme: '+theme+' (original templates retained)')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path('/server'))
    parser.add_argument('theme',choices=['classic',*PALETTES])
    args=parser.parse_args()
    try:
        apply(args.root,args.theme)
    except (OSError,ValueError,KeyError) as exc:
        parser.exit(1,'WebAdmin theme not applied: '+str(exc)+'\n')
