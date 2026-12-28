#!/usr/bin/env python3
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from PyQt5.QtCore import Qt, QTimer, QThreadPool, QRunnable, QObject, pyqtSignal, QSize
from PyQt5.QtGui import QIcon, QFont
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QLabel, QPushButton, QLineEdit,
    QListWidget, QListWidgetItem, QVBoxLayout, QHBoxLayout, QFormLayout,
    QFrame, QPlainTextEdit, QCheckBox, QSystemTrayIcon, QMenu, QMessageBox,
    QScrollArea, QSizePolicy, QSplitter, QStackedWidget
)
import campusnet as core
from visuals import icon, symbol, brand_icon, brand_pixmap, LogHighlight

UNIT = 'campusnet-desktop.service'
OLD_UNIT = 'campusnet.service'
CORE = str(Path(__file__).with_name('campusnet.py'))
STYLE = """
QWidget { color: #193a37; font-family: "Noto Sans CJK SC", "Noto Sans", sans-serif; font-size: 13px; }
QMainWindow, QWidget#base, QWidget#page { background: #f1f5f3; }
QFrame#sidebar { background: #143c36; border: none; }
QLabel#brand { color: #ffffff; font-size: 19px; font-weight: 700; }
QLabel#sideSub { color: #a8ccc3; font-size: 11px; }
QLabel#sideValue { color: #dcf1eb; font-size: 13px; font-weight: 600; }
QPushButton#nav { color: #b8d8cf; background: transparent; border: 0; text-align: left; padding: 11px 14px; border-radius: 9px; font-size: 14px; font-weight: 600; }
QPushButton#nav:hover { color: #fff; background: #24554b; }
QPushButton#nav:checked { color: #fff; background: #28695b; }
QFrame#panel { background: #ffffff; border: 1px solid #dae7e1; border-radius: 14px; }
QFrame#hero { background: qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #17473e,stop:1 #216d5f); border: none; border-radius: 16px; }
QLabel#heroSub { color: #c9e5dc; font-size: 13px; }
QLabel#heading { font-size: 17px; font-weight: 700; color: #193a37; }
QLabel#pageTitle { font-size: 27px; font-weight: 700; color: #193a37; }
QLabel#muted { color: #638079; font-size: 12px; }
QLabel#state { color: #fff; font-size: 27px; font-weight: 700; }
QLabel#pill { background: #2d665b; color: #e3f4ee; border-radius: 11px; padding: 5px 11px; font-size: 12px; font-weight: 600; }
QLabel#metric { font-size: 19px; color: #1d4a41; font-weight: 700; }
QLabel#fieldLabel { color: #365a53; font-weight: 600; font-size: 12px; }
QLineEdit, QListWidget, QPlainTextEdit { background: #f8fbf9; border: 1px solid #d4e3dc; border-radius: 8px; padding: 8px; selection-background-color: #25816e; }
QLineEdit:focus, QListWidget:focus { border: 1px solid #218370; }
QListWidget::item { padding: 5px 6px; border-radius: 5px; }
QListWidget::item:selected { background: #dcefe8; color: #194d42; }
QPushButton { background: #ffffff; border: 1px solid #d0e0d8; border-radius: 8px; padding: 9px 14px; font-weight: 600; color: #244e46; }
QPushButton:hover { background: #edf7f2; border-color: #8fb8aa; }
QPushButton#primary { background: #197b67; border-color: #197b67; color: #ffffff; }
QPushButton#primary:hover { background: #126653; }
QPushButton#primary:pressed { background: #105747; }
QPushButton:disabled, QPushButton#primary:disabled { background: #edf2ef; color: #a3b6af; border-color: #e1e9e4; }
QCheckBox { spacing: 9px; color: #365a53; }
QPlainTextEdit { font-family: "Noto Sans Mono", "Noto Sans CJK SC", monospace; font-size: 12px; color: #36564f; }
QScrollArea, QStackedWidget { border: none; background: transparent; }
QScrollBar:vertical { background: #edf3ef; width: 9px; border-radius: 4px; }
QScrollBar::handle:vertical { background: #bfd3ca; border-radius: 4px; min-height: 28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""

def command(args, timeout=30):
    try:
        p = subprocess.run(args, text=True, encoding='utf-8', errors='replace',
                           capture_output=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except (OSError, subprocess.TimeoutExpired):
        return 1, '', '命令无法执行或超时'

def systemctl(*args):
    return command(['systemctl', '--user', *args])

def active(unit=UNIT):
    return systemctl('is-active', unit)[1].strip() in ('active', 'activating', 'reloading', 'deactivating')

def stop_background():
    # An explicit stop cancels systemd's Restart policy for this run.
    rc, _, _ = systemctl('stop', UNIT)
    if rc != 0:
        return False, '无法停止后台监控，请检查 systemd 用户服务。'
    rc, state, _ = systemctl('show', UNIT, '-p', 'ActiveState', '--value')
    if rc != 0 or state.strip() not in ('inactive', 'failed'):
        return False, '未能确认后台监控已停止，请稍后重试。'
    return True, '后台监控已停止。'


def read_state():
    code, out, _ = systemctl('show', UNIT, '-p', 'ActiveState', '-p', 'UnitFileState', '-p', 'LoadState')
    props = dict(line.split('=',1) for line in out.splitlines() if '=' in line)
    rc, logs, _ = command(['journalctl','--user','-u',UNIT,'-n','75','--no-pager','-o','short-iso'], 10)
    result = {'active': props.get('ActiveState', 'unknown'), 'enabled': props.get('UnitFileState') == 'enabled',
              'available': code == 0 and props.get('LoadState') == 'loaded', 'logs': logs if rc == 0 else '无法读取用户服务日志'}
    if result['active'] == 'active':
        try:
            state = json.loads((core.CONFIG.parent / 'status.json').read_text())
            if time.time() - state['time'] < 120:
                result['network'] = state['state']
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return result

# Parse nmcli terse escaped colon format without relying on locale.
def split_nmcli(line):
    result, current, escaped = [], '', False
    for char in line:
        if escaped:
            current += char
            escaped = False
        elif char == '\\':
            escaped = True
        elif char == ':':
            result.append(current); current = ''
        else:
            current += char
    result.append(current)
    return result

def profiles():
    rc, out, _ = command(['nmcli','-t','-f','UUID,TYPE,NAME','connection','show'], 10)
    if rc != 0:
        return None
    result = []
    for line in out.splitlines():
        fields = split_nmcli(line)
        if len(fields) == 3 and fields[1] in ('802-11-wireless','802-3-ethernet','wifi','ethernet'):
            result.append(tuple(fields))
    return result

class Signals(QObject):
    done = pyqtSignal(object)

class Job(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.signals = Signals()
    def run(self):
        try:
            data = self.fn()
            self.signals.done.emit((True, data))
        except Exception:
            self.signals.done.emit((False, '操作失败，请检查本地配置或服务状态。'))

def label(text, name=None, wrap=False):
    obj = QLabel(text)
    if name: obj.setObjectName(name)
    obj.setWordWrap(wrap)
    return obj

def panel():
    box = QFrame(); box.setObjectName('panel')
    layout = QVBoxLayout(box); layout.setContentsMargins(20,16,20,16); layout.setSpacing(9)
    return box, layout

def button(text, fn, primary=False, glyph=None):
    b=QPushButton(text)
    if primary: b.setObjectName('primary')
    if glyph:
        b.setIcon(icon(glyph, '#ffffff' if primary else '#287263'))
        b.setIconSize(QSize(18,18))
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(fn)
    return b

def icon_label(glyph, color='#287263', size=23):
    out=QLabel(); out.setPixmap(symbol(glyph,color,size)); out.setFixedSize(size,size); return out

def section_title(text, glyph):
    row=QHBoxLayout(); row.setSpacing(8); row.addWidget(icon_label(glyph)); row.addWidget(label(text,'heading')); row.addStretch()
    return row

class Window(QMainWindow):
    def __init__(self, preview=False):
        super().__init__()
        self.preview = preview
        self.pool=QThreadPool(self); self.pool.setMaxThreadCount(3)
        self.running_jobs=set()
        self.busy=False; self.polling=False; self.monitor_active=False
        self.exiting=False; self.exit_pending=False; self.exit_action=None; self.exit_interface_action=None
        self.service_available=False; self.config_loaded=False
        self.last_logs=''; self.selected_profiles=set(); self.manual_status=None; self.initialized=False; self.manual_logs=None
        self.setWindowTitle('校园网助手')
        self.setWindowIcon(brand_icon())
        self.resize(1120, 820); self.setMinimumSize(780, 550)
        self.build()
        if not preview:
            self.load_saved()
            self.refresh_profiles()
            self.poll()
            self.timer=QTimer(self); self.timer.timeout.connect(self.poll); self.timer.start(4000)
            self.setup_tray()
        else:
            self.render_state({'active':'inactive','enabled':False,'available':True,'logs':'','network':None})
    def build(self):
        base=QWidget(); base.setObjectName('base'); self.setCentralWidget(base)
        shell=QHBoxLayout(base); shell.setContentsMargins(0,0,0,0); shell.setSpacing(0)
        sidebar=QFrame(); sidebar.setObjectName('sidebar'); sidebar.setFixedWidth(196)
        side=QVBoxLayout(sidebar); side.setContentsMargins(16,22,16,20); side.setSpacing(8)
        brand=QHBoxLayout(); brand.setSpacing(8)
        mark=QLabel(); mark.setPixmap(brand_pixmap(42)); mark.setFixedSize(42,42); brand.addWidget(mark)
        word=QVBoxLayout(); word.setSpacing(1); word.addWidget(label('校园网助手','brand')); word.addWidget(label('CampusNet','sideSub')); brand.addLayout(word); side.addLayout(brand)
        side.addSpacing(23)
        self.nav_overview=QPushButton('  连接概览'); self.nav_settings=QPushButton('  认证设置')
        for i,(b,glyph) in enumerate(((self.nav_overview,'dashboard'),(self.nav_settings,'settings'))):
            b.setObjectName('nav'); b.setCheckable(True); b.setIcon(icon(glyph,'#dcf4ea')); b.setIconSize(QSize(19,19))
            b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda _,idx=i:self.show_page(idx)); side.addWidget(b)
        side.addStretch()
        side.addWidget(label('认证服务器','sideSub'))
        side.addWidget(label('10.23.2.4','sideValue'))
        side.addSpacing(9); side.addWidget(label('V0.4.3  ·  桌面版','sideSub'))
        shell.addWidget(sidebar)
        self.stack=QStackedWidget(); shell.addWidget(self.stack,1)
        self.overview_layout=self.make_page()
        self.build_overview(self.overview_layout)
        self.settings_layout=self.make_page()
        self.build_settings(self.settings_layout)
        self.show_page(0)
        self.update_buttons()

    def make_page(self):
        scroll=QScrollArea(); scroll.setWidgetResizable(True); scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        page=QWidget(); page.setObjectName('page'); scroll.setWidget(page)
        layout=QVBoxLayout(page); layout.setContentsMargins(24,20,24,16); layout.setSpacing(13)
        self.stack.addWidget(scroll)
        return layout

    def show_page(self,index):
        self.stack.setCurrentIndex(index)
        if index==0 and hasattr(self,'secret'):
            self.secret.setEchoMode(QLineEdit.Password); self.vision.setIcon(icon('eye'))
        self.nav_overview.setChecked(index==0); self.nav_settings.setChecked(index==1)

    def build_overview(self,root):
        header=QHBoxLayout(); header.addWidget(label('连接概览','pageTitle')); header.addStretch()
        header.addWidget(label('ePortal 网页认证','muted')); root.addLayout(header)
        hero=QFrame(); hero.setObjectName('hero'); hl=QVBoxLayout(hero)
        hl.setContentsMargins(23,19,23,20); hl.setSpacing(14)
        top=QHBoxLayout(); top.addWidget(label('当前互联网状态','heroSub')); top.addStretch()
        self.badge=label('正在检查','pill'); top.addWidget(self.badge); hl.addLayout(top)
        middle=QHBoxLayout(); middle.setSpacing(17)
        self.state_icon=QLabel(); self.state_icon.setFixedSize(66,66); self.state_icon.setAlignment(Qt.AlignCenter)
        middle.addWidget(self.state_icon)
        statebox=QVBoxLayout(); statebox.setSpacing(3)
        self.state=label('等待检测','state'); self.detail=label('开始监控后将在后台定时检查连接。','heroSub',True)
        statebox.addWidget(self.state); statebox.addWidget(self.detail); middle.addLayout(statebox,1); hl.addLayout(middle)
        root.addWidget(hero)
        row=QHBoxLayout(); row.setSpacing(9)
        self.start_btn=button('启动监控',self.start,True,'play'); self.stop_btn=button('停止监控',self.stop,False,'stop')
        self.once_btn=button('立即重连',self.once,False,'refresh'); self.check_btn=button('检测网络',self.check,False,'search')
        for b in (self.start_btn,self.stop_btn,self.once_btn,self.check_btn): row.addWidget(b)
        row.addStretch(); root.addLayout(row)

        metrics=QHBoxLayout(); metrics.setSpacing(10)
        config,cl=panel(); cl.addLayout(section_title('认证配置','lock'))
        self.config_metric=label('未配置','metric'); cl.addWidget(self.config_metric)
        configure_btn=button('前往设置',lambda:self.show_page(1),False,'settings'); cl.addWidget(configure_btn)
        auto,al=panel(); al.addLayout(section_title('登录后自启','power'))
        self.auto_metric=label('未开启','metric'); al.addWidget(self.auto_metric); al.addWidget(label('登录系统后恢复监控','muted',True))
        policy,pl=panel(); pl.addLayout(section_title('检测策略','network'))
        pl.addWidget(label('连续 3 轮失败','metric')); pl.addWidget(label('每轮结束后等待 10 秒','muted',True))
        for card in (config,auto,policy): metrics.addWidget(card,1)
        root.addLayout(metrics)
        logbox,lg=panel()
        loghead=QHBoxLayout(); loghead.addLayout(section_title('运行日志','log'),1)
        self.copy_btn=button('复制日志',self.copy_logs,False,'copy'); loghead.addWidget(self.copy_btn); lg.addLayout(loghead)
        lg.addWidget(label('最近服务日志 · 不记录账号、密码或动态认证地址','muted',True))
        self.logs=QPlainTextEdit(); self.logs.setReadOnly(True)
        self.logs.setPlaceholderText('启动监控后将在此显示服务日志')
        self.logs.setMinimumHeight(130); self.highlight=LogHighlight(self.logs.document()); lg.addWidget(self.logs,1)
        root.addWidget(logbox,1)
        self.feedback=label('首次使用请在认证设置中填写凭据。','muted',True); root.addWidget(self.feedback)

    def build_settings(self,root):
        header=QHBoxLayout(); header.addWidget(label('认证设置','pageTitle')); header.addStretch(); header.addWidget(label('本地配置','muted')); root.addLayout(header)
        settings,st=panel(); st.addLayout(section_title('校园网账号','lock'))
        self.account=QLineEdit(); self.account.setPlaceholderText('校园网账号 / 学号')
        self.secret=QLineEdit(); self.secret.setEchoMode(QLineEdit.Password); self.secret.setPlaceholderText('填写新抓包的加密 password')
        self.vision=self.secret.addAction(icon('eye'),QLineEdit.TrailingPosition)
        self.vision.setToolTip('显示或隐藏加密凭据'); self.vision.triggered.connect(self.toggle_secret)
        self.service=QLineEdit('宜宾移动')
        form=QFormLayout(); form.setRowWrapPolicy(QFormLayout.WrapLongRows); form.setVerticalSpacing(11); form.setHorizontalSpacing(15)
        for name,widget in [('校园网账号',self.account),('加密凭据',self.secret),('运营商',self.service)]:
            form.addRow(label(name,'fieldLabel'),widget)
        st.addLayout(form)
        self.saved_hint=label('凭据保存在本机权限为 0600 的文件中。','muted',True); st.addWidget(self.saved_hint)
        root.addWidget(settings)

        connections,ct=panel()
        phead=QHBoxLayout(); phead.addLayout(section_title('校园网连接配置','network'),1)
        self.refresh_btn=button('刷新',self.refresh_profiles,False,'refresh'); phead.addWidget(self.refresh_btn); ct.addLayout(phead)
        ct.addWidget(label('仅勾选校园网有线 / Wi-Fi。留空则交给 NetworkManager 自动重连。','muted',True))
        self.profile_list=QListWidget(); self.profile_list.setMinimumHeight(90); self.profile_list.setMaximumHeight(130); ct.addWidget(self.profile_list)
        root.addWidget(connections)
        options,op=panel(); op.addLayout(section_title('后台运行','power'))
        self.auto=QCheckBox('登录 Linux 后自动启动监控'); self.auto.clicked.connect(self.toggle_autostart)
        op.addWidget(self.auto); op.addWidget(label('关闭窗口后，已启动的后台服务仍会持续运行。','muted',True)); root.addWidget(options)
        self.settings_feedback=label('停止监控后可以修改认证配置。','muted',True)
        actions=QHBoxLayout(); actions.addWidget(self.settings_feedback,1)
        self.save_btn=button('保存配置',self.save,True,'save'); actions.addWidget(self.save_btn)
        root.addLayout(actions); root.addStretch()

    def toggle_secret(self):
        visible=self.secret.echoMode()==QLineEdit.Normal
        self.secret.setEchoMode(QLineEdit.Password if visible else QLineEdit.Normal)
        self.vision.setIcon(icon('eye' if visible else 'eye-off'))

    def copy_logs(self):
        QApplication.clipboard().setText(self.logs.toPlainText())
        self.set_feedback('运行日志已复制。')

    def set_feedback(self,message):
        self.feedback.setText(message)
        self.settings_feedback.setText(message)

    def refresh_summary(self):
        self.config_metric.setText('已保存' if self.config_loaded else '未配置')
        self.auto_metric.setText('已开启' if self.auto.isChecked() else '未开启')

    def apply_connection_state(self,title,detail):
        self.state.setText(title); self.detail.setText(detail)
        if title=='互联网连接正常':
            glyph,accent,background,mode='check','#a6f3cb','#286f5d','online'
        elif title in ('互联网探测失败','未能确认恢复','需要校园网认证'):
            glyph,accent,background,mode='warning','#ffe5a4','#62633f','offline'
        elif title=='认证尝试已暂停':
            glyph,accent,background,mode='warning','#ffd1c8','#714e45','paused'
        elif title in ('监控未启动','等待检测'):
            glyph,accent,background,mode='wifi','#c9e7df','#376d62','inactive'
        else:
            glyph,accent,background,mode='refresh','#b3e9fc','#356b72','working'
        self.state_icon.setPixmap(symbol(glyph,accent,37))
        self.state_icon.setStyleSheet('background: '+background+'; border-radius: 19px;')
        self.state.setStyleSheet('color: '+('#d9ffeb' if mode=='online' else '#ffffff')+';')
        if getattr(self,'tray',None):
            if getattr(self,'tray_mode',None)!=mode:
                self.tray_mode=mode; self.tray.setIcon(brand_icon(mode))
            self.tray.setToolTip('校园网助手 · '+title)

    def create_tray_menu(self):
        menu=QMenu(self)
        menu.addAction(icon('dashboard'),'打开校园网助手',self.show_window)
        menu.addAction(icon('settings'),'认证设置',lambda:(self.show_window(),self.show_page(1)))
        menu.addSeparator()
        self.exit_interface_action=menu.addAction(icon('exit'),'退出界面（后台不停止）',self.exit_interface)
        self.exit_action=menu.addAction(icon('power'),'退出（退出后台）',self.exit_gui)
        self.update_buttons()
        return menu

    def setup_tray(self):
        self.tray=None; self.exiting=False
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray=QSystemTrayIcon(brand_icon('inactive'),self)
            self.tray.setToolTip('校园网助手')
            self.tray.setContextMenu(self.create_tray_menu())
            self.tray.activated.connect(lambda reason: self.show_window() if reason==QSystemTrayIcon.Trigger else None)
            self.tray.show()

    def exit_interface(self):
        if self.busy or self.exit_pending or self.exiting:
            return
        self.finish_exit()

    def show_window(self):
        self.showNormal(); self.raise_(); self.activateWindow()
    def exit_gui(self):
        if self.busy or self.exit_pending or self.exiting:
            return
        if not self.isVisible():
            self.show_window()
        choice=QMessageBox.question(self,'退出程序',
            '退出将停止后台自动重连监控，不会注销校园网。下次登录系统时仍按自启设置运行。\n\n确定退出？',
            QMessageBox.Yes|QMessageBox.No,QMessageBox.No)
        if choice != QMessageBox.Yes:
            return
        self.exit_pending=True; self.busy=True; self.update_buttons()
        self.set_feedback('正在停止后台监控，请稍候……')
        def done(ok,data):
            success,message=data if ok else (False,str(data))
            if success:
                self.finish_exit()
                return
            self.exit_pending=False; self.busy=False
            self.set_feedback(message); self.update_buttons()
            QMessageBox.warning(self,'未能退出',message+'\n程序仍保持运行。')
            self.poll()
        self.dispatch(stop_background,done)

    def finish_exit(self):
        self.exiting=True
        if getattr(self,'timer',None): self.timer.stop()
        if getattr(self,'tray',None): self.tray.hide()
        QApplication.quit()

    def closeEvent(self,event):
        if self.exit_pending and not self.exiting:
            event.ignore()
            return
        if getattr(self,'tray',None) and not getattr(self,'exiting',False):
            event.ignore(); self.hide(); self.tray.showMessage('校园网助手','窗口已隐藏，后台服务状态不变。')
        else: event.accept()
    def dispatch(self,fn,callback):
        job=Job(fn); self.running_jobs.add(job)
        def done(result):
            self.running_jobs.discard(job)
            callback(*result)
        job.signals.done.connect(done); self.pool.start(job)
    def selected(self):
        return [self.profile_list.item(i).data(Qt.UserRole) for i in range(self.profile_list.count()) if self.profile_list.item(i).checkState()==Qt.Checked]
    def load_saved(self):
        try:
            cfg=core.load_config(); self.account.setText(cfg['user']); self.service.setText(cfg['service'])
            self.selected_profiles=set(cfg['profiles']); self.config_loaded=True
            self.saved_hint.setText('已保存凭据。留空可保留原凭据；填入新值可替换。')
            self.set_feedback('已读取本机认证配置。')
        except (OSError,ValueError,KeyError,TypeError): pass
    def refresh_profiles(self):
        if self.profile_list.count(): self.selected_profiles=set(self.selected())
        self.refresh_btn.setEnabled(False)
        def done(ok,data):
            self.refresh_btn.setEnabled(True)
            if not ok or data is None:
                self.set_feedback('无法获取 NetworkManager 配置，请检查 nmcli。'); return
            self.profile_list.clear()
            for uid,typ,name in data:
                item=QListWidgetItem(('Wi-Fi' if typ in ('wifi','802-11-wireless') else '有线')+'  ·  '+name)
                item.setIcon(icon('wifi' if typ in ('wifi','802-11-wireless') else 'network')); item.setFlags(item.flags()|Qt.ItemIsUserCheckable); item.setData(Qt.UserRole,uid)
                item.setCheckState(Qt.Checked if uid in self.selected_profiles else Qt.Unchecked)
                self.profile_list.addItem(item)
            existing={self.profile_list.item(i).data(Qt.UserRole) for i in range(self.profile_list.count())}
            for uid in sorted(self.selected_profiles-existing):
                item=QListWidgetItem('未找到的已保存连接  ·  '+uid[:8]); item.setFlags(item.flags()|Qt.ItemIsUserCheckable)
                item.setData(Qt.UserRole,uid); item.setCheckState(Qt.Checked); self.profile_list.addItem(item)
        self.dispatch(profiles,done)
    def update_buttons(self):
        for b in (self.start_btn,self.stop_btn,self.once_btn,self.check_btn,self.save_btn,self.auto): b.setEnabled(not self.busy)
        self.start_btn.setEnabled(not self.busy and self.service_available and not self.monitor_active and self.config_loaded)
        self.stop_btn.setEnabled(not self.busy and self.monitor_active)
        self.once_btn.setEnabled(not self.busy and not self.monitor_active and self.config_loaded)
        self.check_btn.setEnabled(not self.busy and not self.monitor_active)
        self.save_btn.setEnabled(not self.busy and not self.monitor_active)
        self.auto.setEnabled(not self.busy and self.service_available and self.config_loaded)
        for action in (self.exit_interface_action,self.exit_action):
            if action is not None: action.setEnabled(not self.busy and not self.exiting)
        self.refresh_summary()
    def poll(self):
        if self.polling or self.busy: return
        self.polling=True
        def done(ok,data):
            self.polling=False
            self.initialized=True
            if ok and not self.busy: self.render_state(data)
        def task():
            if not self.initialized: systemctl('daemon-reload')
            return read_state()
        self.dispatch(task,done)
    def render_state(self,data):
        state=data['active']; self.service_available=data['available']
        self.monitor_active=state in ('active','activating','reloading','deactivating')
        self.badge.setText('监控运行中' if self.monitor_active else ('服务不可用' if not self.service_available else ('服务异常' if state=='failed' else '监控已停止')))
        if self.monitor_active:
            self.manual_status=None
            self.manual_logs=None
            mapping={'online':('互联网连接正常','正在后台监控网络。'), 'offline':('互联网探测失败','连续失败后将尝试恢复。'), 'authenticating':('正在认证','使用最新校园网重定向参数。'), 'restoring':('检查网络连接','尝试激活指定的校园网配置。'), 'paused':('认证尝试已暂停','已达本轮重试上限，等待联网或手动重启。')}
            title,detail=mapping.get(data.get('network'),('正在检测','等待后台服务返回网络状态。'))
        elif self.manual_status:
            title,detail=self.manual_status
        else: title,detail=('监控未启动','可检测网络，或保存配置后启动自动重连。')
        self.apply_connection_state(title,detail)
        self.auto.blockSignals(True); self.auto.setChecked(data['enabled']); self.auto.blockSignals(False)
        self.refresh_summary()
        visible_logs=self.manual_logs if self.manual_logs is not None else data['logs']
        if visible_logs!=self.last_logs:
            self.last_logs=visible_logs; self.logs.setPlainText(visible_logs); self.logs.verticalScrollBar().setValue(self.logs.verticalScrollBar().maximum())
        self.update_buttons()
    def start_action(self,fn,finish):
        if self.busy: return
        self.busy=True; self.update_buttons()
        def done(ok,data):
            self.busy=False
            if not ok: self.set_feedback(str(data))
            else: finish(data)
            self.update_buttons(); self.poll()
        self.dispatch(fn,done)
    def save(self):
        user=self.account.text().strip(); secret=self.secret.text().strip(); operator=self.service.text().strip()
        if not secret and self.config_loaded:
            try: secret=core.load_config()['password']
            except (OSError,ValueError,KeyError,TypeError): pass
        if not user or not operator or not re.fullmatch(r'[0-9a-fA-F]{256}',secret):
            self.set_feedback('请输入账号、运营商及 256 位十六进制加密 password。'); return
        choices=self.selected() if self.profile_list.count() else sorted(self.selected_profiles)
        def task():
            if active() or active(OLD_UNIT): return False
            core.save_config(user,secret,operator,choices); return True
        def finish(saved):
            if not saved: self.set_feedback('请先停止正在运行的校园网服务再保存。'); return
            self.config_loaded=True; self.secret.clear(); self.secret.setEchoMode(QLineEdit.Password); self.vision.setIcon(icon('eye')); self.selected_profiles=set(choices)
            self.saved_hint.setText('已保存凭据。留空可保留原凭据；填入新值可替换。')
            self.set_feedback('配置保存成功。')
        self.start_action(task,finish)
    def service_action(self,verb,success):
        def task():
            if verb in ('start','enable') and active(OLD_UNIT): return False,'请先停止旧版 campusnet.service，避免重复认证。'
            if verb == 'start' and not active():
                try: (core.CONFIG.parent / 'status.json').unlink(missing_ok=True)
                except OSError: pass
            rc,_,err=systemctl(verb,UNIT); return rc==0, success if rc==0 else '服务操作失败，请检查 systemd 用户会话。'
        self.start_action(task,lambda data:self.set_feedback(data[1]))
    def start(self): self.service_action('start','后台监控已启动。关闭窗口不会停止服务。')
    def stop(self): self.service_action('stop','后台监控已停止。')
    def toggle_autostart(self,checked): self.service_action('enable' if checked else 'disable','已更新登录后自启设置。')
    def check(self):
        self.manual_status=('正在检测','正在检查互联网和认证页面。'); self.apply_connection_state(*self.manual_status)
        def task():
            client=core.make_client()
            if core.online(client): return ('互联网连接正常','检测通过。未提交任何认证凭据。')
            if core.discover(client): return ('需要校园网认证','已找到可信认证地址（HTTP 或网页跳转）。未提交任何凭据。')
            return ('互联网探测失败','未发现可信校园网认证页面。')
        def finish(result):
            self.manual_status=result; self.apply_connection_state(*result); self.set_feedback('网络检测完成。')
        self.start_action(task,finish)
    def once(self):
        self.manual_status=('正在尝试重连','将进行一次恢复操作并验证互联网。'); self.apply_connection_state(*self.manual_status)
        def task():
            if active() or active(OLD_UNIT): return 2,'请先停止后台监控或旧版服务。'
            rc,out,err=command([sys.executable,CORE,'once'],150); return rc,(out+err)
        def finish(data):
            rc,logs=data
            self.manual_status=('互联网连接正常','单次恢复后互联网检测通过。') if rc==0 else ('未能确认恢复','请查看日志并确认校园网配置。')
            self.apply_connection_state(*self.manual_status); self.set_feedback('单次重连完成。')
            self.manual_logs=logs; self.last_logs=logs; self.logs.setPlainText(logs); self.logs.verticalScrollBar().setValue(self.logs.verticalScrollBar().maximum())
        self.start_action(task,finish)

if __name__=='__main__':
    app=QApplication(sys.argv); app.setApplicationName('校园网助手'); app.setWindowIcon(brand_icon()); app.setStyle('Fusion'); app.setStyleSheet(STYLE)
    if '--preview' in sys.argv:
        view=Window(preview=True)
        view.config_loaded=True
        view.render_state({'active':'active','enabled':True,'available':True,'network':'online','logs':'09:00:00   INFO     后台监控已启动\n09:00:01   INFO     互联网连接正常\n10:15:21   WARNING  互联网探测失败 (3/3)\n10:15:22   INFO     发现校园网认证地址（HTTP 200 页面跳转）\n10:15:25   INFO     互联网连接已恢复'})
        view.set_feedback('界面预览 · 示例状态及日志，非实际联网数据')
        if '--settings' in sys.argv:
            view.render_state({'active':'inactive','enabled':True,'available':True,'logs':''})
            view.account.setText('示例账号'); view.saved_hint.setText('已保存凭据。留空可保留原凭据；填入新值可替换。')
            for name,glyph in [('Wi-Fi  ·  校园网（示例）','wifi'),('有线  ·  校园网（示例）','network')]:
                item=QListWidgetItem(icon(glyph),name); item.setFlags(item.flags()|Qt.ItemIsUserCheckable); item.setCheckState(Qt.Checked); view.profile_list.addItem(item)
            view.show_page(1)
        view.show(); app.processEvents()
        path=sys.argv[sys.argv.index('--preview')+1]; view.grab().save(path); sys.exit(0)
    view=Window(); view.show(); sys.exit(app.exec_())
