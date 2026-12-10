import importlib.util
from pathlib import Path
import tempfile
import os
import subprocess
import unittest

spec = importlib.util.spec_from_file_location('theme', Path(os.environ.get('THEME_SCRIPT', str(Path(__file__).resolve().parents[1]/'webadmin-theme.py'))))
theme = importlib.util.module_from_spec(spec)
spec.loader.exec_module(theme)

FIXTURES = {
    'current_menu.uhtm': b'<a href="%PlayersURI%">Player List</a>',
    'defaults_menu.uhtm': b'<a href="%MapsURI%">Map List</a>',
    'inc/menu_footer.inc': b'<form action="%RestartURI%"></form>',
    'inc/header.inc': b'<head><title>%Title%</title></head>',
    'menu.uhtm': b'<style>header{width:100%%}</style><header><img id="logo" src="logo.gif"><img id="left"><img id="right"><a href="%Link%" target="main">Go</a></header>',
    'current.uhtm': b'<style></style><iframe name="main" src="%Page%"></iframe>',
    'root.uhtm': b'<title>%ServerName% - Remote Server Admin</title><frame id="main" scrolling="No">',
    'current_console_log.uhtm': b'<!-- #include file="inc/header.inc" -->%Log%',
    'current_console_send.uhtm': b'<style>body{background: #135565;}</style><form action="%Action%"><input name="Command"></form>',
}

class ThemeTests(unittest.TestCase):
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, data in FIXTURES.items():
                p = root/'Web'/name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)
            theme.apply(root,'classic')
            for name in ('tactical-ops','military','dark','dark','classic'):
                theme.apply(root,name)
                for file, original in FIXTURES.items():
                    result = (root/'Web'/file).read_bytes()
                    self.assertEqual(theme.TOKENS.findall(original),theme.TOKENS.findall(result))
                    if name == 'classic':
                        self.assertEqual(original,result)
                if name != 'classic':
                    self.assertIn(b'TACTICAL OPS',(root/'Web/menu.uhtm').read_bytes())
            theme.apply(root,'tactical-ops')
            path = root/'Web/menu.uhtm'
            path.write_bytes(path.read_bytes()+b'custom edit')
            with self.assertRaises(ValueError):
                theme.apply(root,'classic')
            self.assertTrue(path.read_bytes().endswith(b'custom edit'))

class ContainerStartupTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('THEME_CONTAINER_TEST') == '1', 'container-only startup checks')
    def test_startup(self):
        root = Path('/server')
        system = root/'System'
        system.mkdir(parents=True, exist_ok=True)
        for name in ('Default.ini', 'TacticalOps-Server.ini'):
            (system/name).write_text('[Engine.GameInfo]\nAdminPassword=game-secret\n')
        engine = system/'ucc-bin'
        engine.write_text('#!/bin/bash\necho ENGINE_STARTED\n')
        engine.chmod(0o755)
        for name, data in FIXTURES.items():
            p = root/'Web'/name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        def run(selected, backend='ut99'):
            env = dict(os.environ, WEBADMIN_THEME=selected, WEBADMIN_BACKEND=backend, ENABLE_WEBADMIN='true',
                       WEBADMIN_PASSWORD='test-only', PUID='0', PGID='0')
            result = subprocess.run(['/start.sh'], env=env, capture_output=True, text=True, check=True)
            self.assertIn('ENGINE_STARTED', result.stdout)
            return result.stdout
        self.assertIn('WebAdmin theme: tactical-ops', run('tactical-ops'))
        self.assertIn(b'TACTICAL OPS', (root/'Web/menu.uhtm').read_bytes())
        self.assertIn('WebAdmin backend: s_SWAT.TOServerAdmin', run('tactical-ops', 'tactical-ops'))
        self.assertIn('Applications[0]=s_SWAT.TOServerAdmin', (system/'TacticalOps-Server.ini').read_text())
        for name in ('Default.ini', 'TacticalOps-Server.ini'):
            self.assertIn('[s_SWAT.TOServerAdmin]', (system/name).read_text())
            self.assertIn('AdminPassword=game-secret', (system/name).read_text())
        self.assertIn('WebAdmin theme: military', run('military'))
        self.assertIn('Applications[0]=UTServerAdmin.UTServerAdmin', (system/'TacticalOps-Server.ini').read_text())
        self.assertIn('WebAdmin theme: dark', run('dark'))
        self.assertIn(b'Map Rotation', (root/'Web/defaults_menu.uhtm').read_bytes())
        self.assertIn('WebAdmin theme: classic', run('classic'))
        for name, data in FIXTURES.items():
            self.assertEqual((root/'Web'/name).read_bytes(), data)
        path = root/'Web/menu.uhtm'
        path.write_bytes(b'custom edit')
        self.assertIn('WARNING: WebAdmin theme could not be applied', run('tactical-ops'))
        self.assertEqual(path.read_bytes(), b'custom edit')

if __name__ == '__main__':
    unittest.main()
