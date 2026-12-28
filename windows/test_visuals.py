import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest
from PyQt5.QtWidgets import QApplication, QLineEdit
from visuals import brand_icon, icon, brand_pixmap
from desktop import Window
app=QApplication.instance() or QApplication([])

class VisualTests(unittest.TestCase):
    def setUp(self):
        self.window=Window(preview=True)
    def tearDown(self):
        self.window.close()
    def test_navigation(self):
        self.assertEqual(self.window.stack.currentIndex(),0)
        self.window.nav_settings.click()
        self.assertEqual(self.window.stack.currentIndex(),1)
        self.assertTrue(self.window.nav_settings.isChecked())
        self.window.nav_overview.click()
        self.assertEqual(self.window.stack.currentIndex(),0)
        self.assertTrue(self.window.nav_overview.isChecked())
    def test_secret_toggle_hides_on_leave(self):
        self.window.show_page(1)
        self.window.secret.setText('synthetic')
        self.window.toggle_secret()
        self.assertEqual(self.window.secret.echoMode(),QLineEdit.Normal)
        self.window.show_page(0)
        self.assertEqual(self.window.secret.echoMode(),QLineEdit.Password)
    def test_summary_and_status(self):
        self.window.config_loaded=True
        self.window.render_state({'active':'active','available':True,'enabled':True,'network':'online','logs':'INFO test'})
        self.assertEqual(self.window.config_metric.text(),'已保存')
        self.assertEqual(self.window.auto_metric.text(),'已开启')
        self.assertEqual(self.window.state.text(),'互联网连接正常')
        self.assertIsNotNone(self.window.state_icon.pixmap())
        self.window.render_state({'active':'active','available':True,'enabled':False,'network':'offline','logs':'WARNING test'})
        self.assertEqual(self.window.state.text(),'互联网探测失败')
        self.assertEqual(self.window.auto_metric.text(),'未开启')
    def test_icons_render(self):
        for name in ('wifi','network','settings','dashboard','play','stop','refresh','search','copy','save','lock','power','log','eye','eye-off'):
            self.assertFalse(icon(name).isNull())
        for state in ('online','offline','working','paused','inactive'):
            self.assertFalse(brand_icon(state).isNull())
        self.assertEqual(brand_pixmap(256).width(),256)

if __name__=='__main__':
    unittest.main()
