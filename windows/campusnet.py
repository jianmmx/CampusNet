#!/usr/bin/env python3
"""CampusNet: shared ePortal client, Windows edition."""
import html
import http.cookiejar
import json
import logging
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from win_storage import CONFIG, load_config, save_config

PORTAL = "http://10.23.2.4"
LOGIN = PORTAL + "/eportal/InterFace.do?method=login"
HTTPS_PROBES = (
    ("https://www.msftconnecttest.com/connecttest.txt", b"Microsoft Connect Test"),
    ("https://connectivitycheck.gstatic.com/generate_204", None),
    ("https://connect.rom.miui.com/generate_204", None),
)
HTTP_PROBES = (
    "http://www.baidu.com/",
    "http://neverssl.com/",
    "http://www.msftconnecttest.com/connecttest.txt",
    "http://connectivitycheck.gstatic.com/generate_204",
    "http://connect.rom.miui.com/generate_204",
    PORTAL + "/",
)
LOG = logging.getLogger("campusnet")
STOP_REQUESTED = lambda: False

class StopRequested(Exception):
    pass

def stop_check():
    if STOP_REQUESTED():
        raise StopRequested()

def interruptible_sleep(seconds):
    until=time.monotonic()+seconds
    while True:
        stop_check()
        remaining=until-time.monotonic()
        if remaining <= 0: return
        time.sleep(min(remaining,0.2))



class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def make_client():
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}), NoRedirect(),
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
    )


def fetch(client, url, data=None, headers=None):
    """Returns status, headers, small body; never follows redirects."""
    stop_check()
    req = urllib.request.Request(url, data=data, headers=headers or {})
    try:
        with client.open(req, timeout=5) as res:
            return res.status, res.headers, res.read(8192)
    except urllib.error.HTTPError as err:
        with err:
            return err.code, err.headers, err.read(8192)
    except (OSError, ValueError):
        return 0, {}, b""


def online(client):
    for url, expected in HTTPS_PROBES:
        status, _, body = fetch(client, url)
        if ((expected is None and status == 204)
                or (expected is not None and status == 200 and body.strip() == expected)):
            return True
    return False


def portal_url(base, location):
    """Accept only a fresh redirect to the known campus login page."""
    if not location:
        return None
    try:
        url = urllib.parse.urljoin(base, location)
        parsed = urllib.parse.urlsplit(url)
        if (parsed.scheme != "http" or parsed.hostname != "10.23.2.4"
                or parsed.port not in (None, 80) or parsed.username is not None
                or parsed.password is not None or parsed.path != "/eportal/index.jsp"
                or parsed.fragment):
            return None
        fields = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
        if not all(fields.get(k, [""])[0] for k in ("wlanuserip", "nasip", "mac")):
            return None
        return url
    except ValueError:
        return None


REDIRECT_CODES = (301, 302, 303, 307, 308)
# Only the known campus origin is eligible for an intermediate GET.
INTERMEDIATE_PATHS = {
    "/eportal/redirector.jsp",
    "/eportal/redirectortosuccess.jsp",
}


def body_portal_url(base, body):
    """Static extraction of the observed HTTP 200 JavaScript portal redirect.

    Never execute JavaScript, never follow arbitrary links, and never log the
    dynamic query string.  The actual response was a short 492-byte page.
    """
    content = html.unescape(body.decode("utf-8", errors="replace")).replace(r"\/", "/")
    lower = content.lower()
    if "location" not in lower and "http-equiv" not in lower:
        return None
    pattern = r"""http://10\.23\.2\.4(?::80)?/eportal/index\.jsp\?[^\s"'<>\\]+"""
    for match in re.finditer(pattern, content):
        target = portal_url(base, match.group())
        if target:
            return target
    return None


def trusted_intermediate(base, location):
    if not location:
        return None
    try:
        target = urllib.parse.urljoin(base, location)
        p = urllib.parse.urlsplit(target)
        if (p.scheme == "http" and p.hostname == "10.23.2.4"
                and p.port in (None, 80) and p.username is None
                and p.password is None and not p.fragment
                and p.path in INTERMEDIATE_PATHS):
            return target
    except ValueError:
        pass
    return None


def discover(client):
    for probe in HTTP_PROBES:
        url = probe
        visited = set()
        for _ in range(3):
            if url in visited:
                break
            visited.add(url)
            status, headers, body = fetch(client, url)
            if status in REDIRECT_CODES:
                location = headers.get("Location")
                target = portal_url(url, location)
                if target:
                    LOG.info("发现校园网认证地址（HTTP %s 重定向）", status)
                    return target
                next_url = trusted_intermediate(url, location)
                if not next_url:
                    break
                url = next_url
            elif status == 200:
                target = body_portal_url(url, body)
                if target:
                    LOG.info("发现校园网认证地址（HTTP 200 页面跳转），已提取动态参数")
                    return target
                break
            else:
                break
    return None


def login_data(config, target):
    return urllib.parse.urlencode({
        "userId": config["user"],
        "password": config["password"],
        "service": config["service"],
        "queryString": urllib.parse.urlsplit(target).query,
        "operatorPwd": "", "operatorUserId": "", "validcode": "",
        "passwordEncrypt": "true",
    }).encode("utf-8")


def authenticate(client, config, target):
    if portal_url(PORTAL, target) != target:
        return False
    status, _, _ = fetch(client, target)
    if status != 200:
        LOG.warning("登录页面不可用，本次不提交凭据")
        return False
    status, _, response = fetch(client, LOGIN, login_data(config, target), {
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Origin": PORTAL,
        "Referer": target,
        "X-Requested-With": "XMLHttpRequest",
    })
    LOG.info("认证接口 HTTP 状态: %s；正在验证互联网", status)
    try:
        result = json.loads(response.decode("utf-8", errors="replace"))
        if isinstance(result, dict):
            code = result.get("result")
            if isinstance(code, str) and code.lower() in ("success", "ok"):
                LOG.info("认证接口返回成功标志；仍须验证互联网")
            elif isinstance(code, str) and code.lower() in ("fail", "failure", "error"):
                LOG.warning("认证接口返回失败标志；请检查本地凭据或认证格式")
    except (ValueError, TypeError):
        pass
    interruptible_sleep(3)
    return online(client)


def restore_link(profiles):
    LOG.info("未发现可认证页面，保持 Windows 网卡及现有连接不变")
    
def publish_status(state):
    """Runtime status is independent of credentials; atomic, private file."""
    import tempfile
    try:
        CONFIG.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=CONFIG.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump({"state": state, "time": time.time()}, out)
            os.replace(tmp, CONFIG.parent / "status.json")
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
    except OSError:
        pass


def run(config, once=False):
    failures = attempts = 0
    next_retry = 0
    was_online = None
    while True:
        stop_check()
        client = make_client()
        if online(client):
            publish_status("online")
            if was_online is not True:
                LOG.info("互联网连接正常")
            failures = attempts = 0
            next_retry = 0
            was_online = True
            if once:
                return 0
        else:
            publish_status("paused" if attempts >= 3 else "offline")
            was_online = False
            failures += 1
            if failures <= 3:
                LOG.warning("互联网探测失败 (%s/3)", min(failures, 3))
            if (once or failures >= 3) and time.monotonic() >= next_retry:
                target = discover(client)
                if target:
                    if attempts >= 3:
                        publish_status("paused")
                        LOG.warning("本轮已尝试认证 3 次；暂停提交，等待联网或手动重启")
                        next_retry = time.monotonic() + 300
                    else:
                        attempts += 1
                        publish_status("authenticating")
                        LOG.info("检测到校园网认证重定向，尝试认证 (%s/3)", attempts)
                        if authenticate(client, config, target):
                            publish_status("online")
                            LOG.info("互联网连接已恢复")
                            failures = attempts = 0
                            next_retry = 0
                            was_online = True
                            if once:
                                return 0
                        else:
                            publish_status("offline")
                            LOG.warning("认证未能恢复互联网；可能凭据已失效或探测地址不通")
                            next_retry = time.monotonic() + min(60 * 2 ** (attempts - 1), 300)
                else:
                    LOG.info("未找到可信认证页面跳转，本轮不提交凭据")
                    publish_status("restoring")
                    restore_link(config["profiles"])
                    next_retry = time.monotonic() + 60
            if once:
                return 1
        interruptible_sleep(10)

