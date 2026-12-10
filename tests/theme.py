import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('theme', Path(__file__).resolve().parents[1]/'webadmin-theme.py')
theme = importlib.util.module_from_spec(spec)
spec.loader.exec_module(theme)

FIXTURES = {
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
            for name in ('tactical-ops','dark','dark','classic'):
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

if __name__ == '__main__':
    unittest.main()
