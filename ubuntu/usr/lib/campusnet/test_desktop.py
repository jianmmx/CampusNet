import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from PyQt5.QtWidgets import QApplication
from PyQt5.QtTest import QTest
import campusnet as core
import desktop as d

app=QApplication.instance() or QApplication([])
app.setStyle('Fusion')
app.setStyleSheet(d.STYLE)
STATE={'active':'inactive','enabled':False,'available':True,'logs':'test log'}

class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.tmp=Path(self.temp.name)/'config.json'
        self.cfg=patch.object(core,'CONFIG',self.tmp); self.cfg.start()
        self.state=patch.object(d,'read_state',return_value=STATE); self.state.start()
        self.ctl=patch.object(d,'systemctl',return_value=(0,'inactive','')); self.ctl_mock=self.ctl.start()
        self.window=d.Window(preview=True)
        self.window.show()
        app.processEvents()
    def tearDown(self):
        self.wait()
        self.window.close()
        self.window.pool.waitForDone(2000)
        self.cfg.stop(); self.state.stop(); self.ctl.stop(); self.temp.cleanup()
    def wait(self):
        deadline=time.monotonic()+4
        while self.window.running_jobs and time.monotonic()<deadline:
            QTest.qWait(20)
        self.assertFalse(self.window.running_jobs)
    def test_invalid_configuration(self):
        self.window.account.setText('test')
        self.window.secret.setText('bad')
        self.window.save_btn.click()
        self.assertFalse(self.tmp.exists())
        self.assertIn('256',self.window.feedback.text())
    def test_save_and_reload(self):
        self.window.account.setText('test')
        self.window.secret.setText('a'*256)
        self.window.save_btn.click(); self.wait()
        self.assertEqual(core.load_config()['user'],'test')
        self.assertEqual(self.tmp.stat().st_mode & 0o777,0o600)
        self.assertEqual(self.window.secret.text(),'')
        self.assertTrue(self.window.start_btn.isEnabled())
    def test_service_running_state(self):
        self.window.config_loaded=True
        self.window.render_state(dict(STATE,active='active',enabled=True,network='online'))
        self.assertTrue(self.window.stop_btn.isEnabled())
        self.assertFalse(self.window.once_btn.isEnabled())
        self.assertFalse(self.window.save_btn.isEnabled())
        self.assertEqual(self.window.state.text(),'互联网连接正常')
        self.assertTrue(self.window.auto.isChecked())
    def test_manual_check(self):
        with patch.object(core,'make_client'),patch.object(core,'online',return_value=False),patch.object(core,'discover',return_value='test'):
            self.window.check_btn.click(); self.wait()
        self.assertIn('需要校园网认证',self.window.state.text())
    def test_profile_parser(self):
        self.assertEqual(d.split_nmcli(r'id:802-11-wireless:Campus\:wifi'),['id','802-11-wireless','Campus:wifi'])
    def test_service_start(self):
        self.window.config_loaded=True
        self.window.render_state(STATE)
        self.window.start_btn.click(); self.wait()
        self.ctl_mock.assert_any_call('start',d.UNIT)
        self.assertIn('已启动',self.window.feedback.text())

if __name__=='__main__':
    unittest.main()
