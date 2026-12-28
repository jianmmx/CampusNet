"""Current-user Windows DPAPI credential storage; no plaintext credential file."""
import base64
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import re
import tempfile

DATA_DIR = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData' / 'Local'))) / 'CampusNet'
CONFIG = DATA_DIR / 'config.json'

class DATA_BLOB(ctypes.Structure):
    _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_ubyte))]

def _dpapi(data, decrypt=False):
    if os.name != 'nt':
        raise OSError('Windows DPAPI 仅可在 Windows 使用')
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    source = ctypes.create_string_buffer(data)
    incoming = DATA_BLOB(len(data), ctypes.cast(source, ctypes.POINTER(ctypes.c_ubyte)))
    outgoing = DATA_BLOB()
    ptr = ctypes.POINTER(DATA_BLOB)
    fn = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    fn.argtypes = [ptr, ctypes.POINTER(wintypes.LPWSTR) if decrypt else wintypes.LPCWSTR,
                   ptr, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ptr]
    fn.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    # 0x01 = CRYPTPROTECT_UI_FORBIDDEN. Do not use machine-wide scope.
    if not fn(ctypes.byref(incoming), None, None, None, None, 1, ctypes.byref(outgoing)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(outgoing.pbData, outgoing.cbData)
    finally:
        kernel.LocalFree(ctypes.cast(outgoing.pbData, ctypes.c_void_p))

def _validate(user, secret, service):
    if not isinstance(user,str) or not user.strip() or not isinstance(service,str) or not service.strip():
        raise ValueError('需要账号和运营商')
    if not isinstance(secret,str) or not re.fullmatch(r'[0-9a-fA-F]{256}',secret):
        raise ValueError('需要 256 位十六进制加密 password')

def save_config(user, secret, service, profiles=()):
    _validate(user, secret, service)
    sealed = _dpapi(secret.encode('ascii'))
    # The original portal password field is protected at rest by current-user DPAPI.
    payload = {'user':user, 'service':service, 'password_dpapi':base64.b64encode(sealed).decode('ascii')}
    CONFIG.parent.mkdir(parents=True,exist_ok=True)
    fd, temporary=tempfile.mkstemp(dir=CONFIG.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as out:
            json.dump(payload,out,ensure_ascii=False)
        os.replace(temporary,CONFIG)
    finally:
        if os.path.exists(temporary): os.unlink(temporary)

def load_config():
    cfg=json.loads(CONFIG.read_text(encoding='utf-8'))
    secret=_dpapi(base64.b64decode(cfg['password_dpapi'],validate=True),decrypt=True).decode('ascii')
    _validate(cfg['user'],secret,cfg['service'])
    return {'user':cfg['user'],'password':secret,'service':cfg['service'],'profiles':[]}
