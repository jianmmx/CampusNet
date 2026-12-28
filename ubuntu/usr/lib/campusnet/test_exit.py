import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest
from unittest.mock import patch, Mock, call
from PyQt5.QtWidgets import QApplication, QMessageBox
from PyQt5.QtTest import QTest
from desktop import Window, stop_background, UNIT
import desktop as d
app=QApplication.instance() or QApplication([])

class ExitTests(unittest.TestCase):
    def test_success_stop_and_verify(self):
        with patch.object(d,'systemctl',side_effect=[(0,'',''),(0,'inactive\n','')]) as ctl:
            self.assertTrue(stop_background()[0])
            self.assertEqual(ctl.call_args_list,[call('stop',UNIT),call('show',UNIT,'-p','ActiveState','--value')])
    def test_stop_failed(self):
        with patch.object(d,'systemctl',return_value=(1,'','error')) as ctl:
            self.assertFalse(stop_background()[0])
            self.assertEqual(ctl.call_count,1)
    def test_still_active(self):
        with patch.object(d,'systemctl',side_effect=[(0,'',''),(0,'active\n','')]):
            self.assertFalse(stop_background()[0])
    def setUp(self):
        self.window=Window(preview=True); self.window.show(); self.menu=self.window.create_tray_menu()
    def tearDown(self):
        self.window.pool.waitForDone(2000)
        self.window.exit_pending=False; self.window.close()
    def _wait(self):
        for _ in range(100):
            if not self.window.running_jobs: break
            QTest.qWait(15)
        self.assertFalse(self.window.running_jobs)
    def test_tray_action_stops_then_quits(self):
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes), \
             patch.object(d,'stop_background',return_value=(True,'ok')) as stop, \
             patch.object(self.window,'finish_exit') as finish:
            self.window.exit_action.trigger(); self._wait()
            stop.assert_called_once(); finish.assert_called_once()
    def test_cancel(self):
        with patch.object(QMessageBox,'question',return_value=QMessageBox.No), \
             patch.object(d,'stop_background') as stop:
            self.window.exit_action.trigger(); stop.assert_not_called()
    def test_failure_does_not_quit(self):
        with patch.object(QMessageBox,'question',return_value=QMessageBox.Yes), \
             patch.object(d,'stop_background',return_value=(False,'mock failure')), \
             patch.object(QMessageBox,'warning') as warning, \
             patch.object(self.window,'finish_exit') as finish, \
             patch.object(self.window,'poll'):
            self.window.exit_action.trigger(); self._wait()
            finish.assert_not_called(); warning.assert_called_once()
            self.assertTrue(self.window.exit_action.isEnabled())
    def test_menu_labels_and_order(self):
        self.assertEqual([a.text() for a in self.menu.actions() if not a.isSeparator()],[
            '打开校园网助手','认证设置','退出界面（后台不停止）','退出（退出后台）'])
    def test_exit_interface_does_not_stop_service(self):
        with patch.object(d,'stop_background') as stop, patch.object(d,'systemctl') as ctl, \
             patch.object(self.window,'finish_exit') as finish:
            self.window.exit_interface_action.trigger()
            finish.assert_called_once()
            stop.assert_not_called(); ctl.assert_not_called()
    def test_busy_exit_disabled(self):
        self.window.busy=True; self.window.update_buttons()
        self.assertFalse(self.window.exit_action.isEnabled())
        self.assertFalse(self.window.exit_interface_action.isEnabled())

if __name__=='__main__':
    unittest.main()
