import importlib.util
import os
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('config_editor', Path(os.environ.get('CONFIG_SCRIPT', str(Path(__file__).resolve().parents[1]/'webadmin-config.py'))))
cfg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cfg)

class ConfigTests(unittest.TestCase):
    def test_stage_apply(self):
        with tempfile.TemporaryDirectory() as tmp:
            system = Path(tmp)/'System'
            system.mkdir()
            nexgen = system/'Nexgen.ini'
            nexgen.write_bytes(b'[Nexgen113.NexgenConfig]\r\nServerName=Old\r\nShortName=\r\nMOTDLine1=Hello\r\nAdminPassword=private\r\n[Other]\r\nServerName=Unchanged\r\n')
            game = system/'TacticalOps-Server.ini'
            game.write_bytes(b'[Engine.GameInfo]\nAdminPassword=secret\n[s_SWAT.s_SWATGame]\nbForceRespawn=False\nRoundDuration=4\nbEnableBallistics=False\n')
            original = nexgen.read_bytes()
            cfg.stage(system,game.name,'nexgen',{'nexgen113.nexgenconfig|servername':'SiN7eK Tactical Ops'})
            cfg.stage(system,game.name,'rules',{'s_swat.s_swatgame|bforcerespawn':'True'})
            cfg.stage(system,game.name,'gameplay',{'s_swat.s_swatgame|benableballistics':'True'})
            self.assertEqual(nexgen.read_bytes(),original)
            with self.assertRaises(ValueError):
                cfg.stage(system,game.name,'nexgen',{'nexgen113.nexgenconfig|servername':'Bad\nAdminPassword=bad'})
            with self.assertRaises(ValueError):
                cfg.stage(system,game.name,'nexgen',{'nexgen113.nexgenconfig|adminpassword':'bad'})
            cfg.apply(system,game.name)
            self.assertEqual(nexgen.read_bytes(),original.replace(b'ServerName=Old',b'ServerName=SiN7eK Tactical Ops'))
            self.assertEqual((system/'Nexgen.ini.webadmin-backup').read_bytes(),original)
            self.assertIn(b'bForceRespawn=True',game.read_bytes())
            self.assertIn(b'bEnableBallistics=True',game.read_bytes())
            self.assertIn(b'AdminPassword=secret',game.read_bytes())
            self.assertFalse((system/cfg.STATE).exists())
            cfg.apply(system,game.name)
    def test_theme_and_return_url(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            system = Path(tmp)/'System'
            system.mkdir()
            with patch.object(cfg.subprocess,'run') as run:
                cfg.change_theme(system,'military')
                self.assertEqual(cfg.selected_theme(system),'military')
                run.assert_called_once()
                with self.assertRaises(ValueError):
                    cfg.change_theme(system,'../../bad')
            self.assertEqual(cfg.webadmin_url('192.168.1.61:5081','5080'),'http://192.168.1.61:5080/ServerAdmin/')
            self.assertEqual(cfg.webadmin_url('evil@host','5080'),'')
    def test_templates(self):
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            original = web/'TO_defaults_rules.uhtm'
            original.write_bytes(b'original')
            cfg.install_templates(web,5081,True)
            self.assertEqual(original.read_bytes(),b'original')
            fallback = web/'TO_defaults_settings.uhtm'
            self.assertIn(b':5081/gameplay',fallback.read_bytes())
            cfg.install_templates(web,5081,True)
            self.assertEqual(original.read_bytes(),b'original')
    def test_case_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            web = Path(tmp)
            (web/'to_defaults_rules.uhtm').write_bytes(b'original rules')
            cfg.install_templates(web,5081,False)
            self.assertEqual((web/'TO_defaults_rules.uhtm').read_bytes(),b'original rules')
            self.assertFalse((web/'TO_defaults_settings.uhtm').exists())
if __name__ == '__main__':
    unittest.main()
