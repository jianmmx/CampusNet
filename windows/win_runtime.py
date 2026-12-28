"""Independent background worker, explicit control and opt-in current-user logon launch."""
import errno
import io
import json
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import subprocess
import sys
import time
from contextlib import contextmanager

import campusnet as core
from win_storage import DATA_DIR

WORKER_LOCK = DATA_DIR / 'worker.lock'
CONTROL_LOCK = DATA_DIR / 'control.lock'
STOP = DATA_DIR / 'stop.request'
LOG_FILE = DATA_DIR / 'campusnet.log'
STATUS = DATA_DIR / 'status.json'
RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
RUN_NAME = 'CampusNet'
FORMAT = '%(asctime)s %(levelname)s %(message)s'

@contextmanager
def file_lock(path, timeout=0):
    """OS-backed, automatically released on exit. A stale lock file is harmless."""
    path.parent.mkdir(parents=True,exist_ok=True)
    handle=path.open('a+b')
    locked=False
    try:
        handle.seek(0,os.SEEK_END)
        if handle.tell()==0:
            handle.write(b'0'); handle.flush()
        deadline=time.monotonic()+timeout
        while True:
            try:
                handle.seek(0)
                if os.name=='nt':
                    import msvcrt
                    msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
                else:
                    # Allows offline process-lock tests; Windows is the target.
                    import fcntl
                    fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
                locked=True
                break
            except OSError as exc:
                if exc.errno not in (errno.EACCES,errno.EAGAIN,errno.EDEADLK):
                    raise
                if time.monotonic()>=deadline: break
                time.sleep(.1)
        yield locked
    finally:
        if locked:
            handle.seek(0)
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(),fcntl.LOCK_UN)
        handle.close()

def active():
    with file_lock(WORKER_LOCK) as acquired:
        return not acquired

def app_command(mode):
    if getattr(sys,'frozen',False):
        return [str(Path(sys.executable).resolve()),mode]
    executable=Path(sys.executable)
    if os.name=='nt' and executable.name.lower()=='python.exe' and executable.with_name('pythonw.exe').exists():
        executable=executable.with_name('pythonw.exe')
    return [str(executable.resolve()),str(Path(__file__).with_name('desktop.py').resolve()),mode]

def start_background():
    with file_lock(CONTROL_LOCK,5) as control:
        if not control: return False,'另一个操作正在进行，请稍后重试。'
        if active(): return True,'后台监控已运行。'
        try:
            core.load_config()
            STOP.unlink(missing_ok=True); STATUS.unlink(missing_ok=True)
            env=os.environ.copy()
            # A separately launched frozen onefile process must unpack independently.
            env['PYINSTALLER_RESET_ENVIRONMENT']='1'
            flags=0
            if os.name=='nt':
                flags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
            proc=subprocess.Popen(app_command('--worker'),stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                  creationflags=flags,env=env,close_fds=True)
            deadline=time.monotonic()+30
            while time.monotonic()<deadline:
                if proc.poll() is not None:
                    return False,'后台进程未能启动，请检查凭据配置及日志。'
                if active():
                    return True,'后台监控已启动。退出界面不会停止监控。'
                time.sleep(.2)
        except (OSError,ValueError,KeyError,TypeError):
            return False,'启动失败，请检查本机凭据配置。'
        return False,'未能确认后台进程启动，请稍后检查状态。'

def stop_background():
    with file_lock(CONTROL_LOCK,5) as control:
        if not control: return False,'另一个操作正在进行，请稍后重试。'
        try:
            if not active(): return True,'后台监控已停止。'
            STOP.touch()
            deadline=time.monotonic()+65
            while time.monotonic()<deadline:
                if not active(): return True,'后台监控已停止。'
                time.sleep(.2)
        except OSError:
            return False,'无法请求停止后台监控。'
        return False,'未能确认后台已退出，界面保持运行；请稍后再试。'

def autostart_enabled():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,RUN_KEY) as key:
            value,_=winreg.QueryValueEx(key,RUN_NAME)
        return value==subprocess.list2cmdline(app_command('--autostart'))
    except FileNotFoundError:
        return False

def set_autostart(enabled):
    import winreg
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER,RUN_KEY) as key:
            if enabled:
                winreg.SetValueEx(key,RUN_NAME,0,winreg.REG_SZ,subprocess.list2cmdline(app_command('--autostart')))
            else:
                try: winreg.DeleteValue(key,RUN_NAME)
                except FileNotFoundError: pass
        return True,'登录后自启设置已更新。'
    except OSError:
        return False,'无法更新当前用户的 Windows 自启设置。'

def read_logs():
    try:
        with LOG_FILE.open('rb') as stream:
            stream.seek(0,os.SEEK_END)
            stream.seek(max(0,stream.tell()-65536))
            content=stream.read().decode('utf-8',errors='replace')
        return '\n'.join(content.splitlines()[-75:])
    except OSError:
        return ''

def read_state():
    try:
        running=active(); enabled=autostart_enabled()
        result={'active':'active' if running else 'inactive','enabled':enabled,'available':True,'logs':read_logs()}
        if running:
            try:
                state=json.loads(STATUS.read_text(encoding='utf-8'))
                if time.time()-state['time']<120: result['network']=state['state']
            except (OSError,ValueError,KeyError,TypeError): pass
        return result
    except (OSError,ImportError):
        return {'active':'unknown','enabled':False,'available':False,'logs':read_logs()}

def worker_main():
    with file_lock(WORKER_LOCK) as acquired:
        if not acquired: return 0
        DATA_DIR.mkdir(parents=True,exist_ok=True)
        logger=core.LOG
        logger.setLevel(logging.INFO); logger.propagate=False
        handler=RotatingFileHandler(LOG_FILE,maxBytes=512*1024,backupCount=2,encoding='utf-8')
        handler.setFormatter(logging.Formatter(FORMAT)); logger.addHandler(handler)
        core.STOP_REQUESTED=STOP.exists
        try:
            core.stop_check()
            cfg=core.load_config()
            logger.info('Windows 后台监控已启动')
            return core.run(cfg)
        except core.StopRequested:
            logger.info('后台监控已停止'); return 0
        except Exception:
            logger.error('后台监控异常退出，请检查配置及网络'); return 2
        finally:
            core.STOP_REQUESTED=lambda: False
            logger.removeHandler(handler); handler.close()

def run_once():
    with file_lock(WORKER_LOCK) as acquired:
        if not acquired: return 2,'请先停止后台监控。'
        buffer=io.StringIO()
        handler=logging.StreamHandler(buffer); handler.setFormatter(logging.Formatter(FORMAT))
        previous=core.LOG.level
        core.LOG.setLevel(logging.INFO); core.LOG.addHandler(handler)
        try:
            rc=core.run(core.load_config(),once=True)
        except Exception:
            rc=2; core.LOG.error('单次恢复失败，请检查本地配置')
        finally:
            core.LOG.removeHandler(handler); core.LOG.setLevel(previous); handler.close()
        return rc,buffer.getvalue()
