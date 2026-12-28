import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock, MagicMock
from PyQt5.QtWidgets import QApplication, QMessageBox
from PyQt5.QtTest import QTest
import win_storage as storage
import win_runtime as runtime
import campusnet as core
import desktop as d
app=QApplication.instance() or QApplication([])

class StorageTests(unittest.TestCase):
    def test_config_no_plaintext_and_roundtrip_mock(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(storage,'CONFIG',Path(temp)/'config.json'):
            secret='a'*256
            def seal(value,decrypt=False):
                return b'a'*256 if decrypt else b'opaque-synthetic-blob'
            with patch.object(storage,'_dpapi',side_effect=seal):
                storage.save_config('demo',secret,'demo')
                self.assertNotIn(secret,storage.CONFIG.read_text())
                self.assertEqual(storage.load_config()['password'],secret)
    @unittest.skipUnless(os.name=='nt','Requires actual Windows DPAPI')
    def test_windows_dpapi_roundtrip(self):
        text=b'synthetic credential only'
        protected=storage._dpapi(text)
        self.assertNotEqual(protected,text)
        self.assertEqual(storage._dpapi(protected,decrypt=True),text)

class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        p=Path(self.temp.name)
        self.patch=patch.multiple(runtime,DATA_DIR=p,WORKER_LOCK=p/'worker.lock',
            CONTROL_LOCK=p/'control.lock',STOP=p/'stop.request',LOG_FILE=p/'test.log',STATUS=p/'status.json')
        self.patch.start()
    def tearDown(self):
        self.patch.stop(); self.temp.cleanup()
    def test_lock_excludes_second_worker(self):
        self.assertFalse(runtime.active())
        with runtime.file_lock(runtime.WORKER_LOCK) as ok:
            self.assertTrue(ok)
            self.assertTrue(runtime.active())
        self.assertFalse(runtime.active())
    def test_stop_not_running(self):
        self.assertTrue(runtime.stop_background()[0])
        self.assertFalse(runtime.STOP.exists())
    def test_stop_requests_then_verifies(self):
        with patch.object(runtime,'active',side_effect=[True,False]):
            self.assertTrue(runtime.stop_background()[0])
            self.assertTrue(runtime.STOP.exists())
    def test_start_spawns_independent_worker(self):
        fake=Mock(); fake.poll.return_value=None
        runtime.STOP.touch()
        with patch.object(runtime,'active',side_effect=[False,True]), patch.object(core,'load_config',return_value={}), patch.object(runtime.subprocess,'Popen',return_value=fake) as spawn:
            self.assertTrue(runtime.start_background()[0])
            self.assertIn('--worker',spawn.call_args.args[0])
            self.assertEqual(spawn.call_args.kwargs['env']['PYINSTALLER_RESET_ENVIRONMENT'],'1')
            self.assertFalse(runtime.STOP.exists())
    def test_worker_does_not_start_twice(self):
        with runtime.file_lock(runtime.WORKER_LOCK), patch.object(core,'run') as run:
            self.assertEqual(runtime.worker_main(),0)
            run.assert_not_called()
    def test_worker_routine_and_release(self):
        with patch.object(core,'load_config',return_value={}),patch.object(core,'run',return_value=0) as run:
            self.assertEqual(runtime.worker_main(),0)
            run.assert_called_once_with({})
            self.assertIn('Windows 后台监控已启动',runtime.read_logs())
            self.assertFalse(runtime.active())
    def test_registry_autostart_explicit_mock(self):
        fake=MagicMock()
        fake.HKEY_CURRENT_USER=1; fake.REG_SZ=1
        fake.CreateKey.return_value.__enter__.return_value='key'
        with patch.dict(sys.modules,{'winreg':fake}):
            self.assertTrue(runtime.set_autostart(True)[0])
            args=fake.SetValueEx.call_args.args
            self.assertEqual(args[1],runtime.RUN_NAME)
            self.assertIn('--autostart',args[-1])
            self.assertTrue(runtime.set_autostart(False)[0])
            fake.DeleteValue.assert_called_once()

class GuiTests(unittest.TestCase):
    def setUp(self):
        self.window=d.Window(preview=True); self.menu=self.window.create_tray_menu(); self.window.show()
    def tearDown(self):
        self.window.pool.waitForDone(2000); self.window.exit_pending=False; self.window.close()
    def wait(self):
        for _ in range(100):
            if not self.window.running_jobs: break
            QTest.qWait(15)
        self.assertFalse(self.window.running_jobs)
    def test_tray_two_exits(self):
        self.assertEqual([a.text() for a in self.menu.actions() if not a.isSeparator()],['打开校园网助手','认证设置','退出界面（后台不停止）','退出（退出后台）'])
        with patch.object(runtime,'stop_background') as stop, patch.object(self.window,'finish_exit') as quit:
            self.window.exit_interface_action.trigger()
            quit.assert_called_once(); stop.assert_not_called()
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes), patch.object(runtime,'stop_background',return_value=(True,'ok')) as stop, patch.object(self.window,'finish_exit') as quit:
            self.window.exit_action.trigger(); self.wait()
            stop.assert_called_once(); quit.assert_called_once()

if __name__=='__main__':
    unittest.main()
