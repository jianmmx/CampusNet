import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
import campusnet as c

TARGET = c.PORTAL + "/eportal/index.jsp?wlanuserip=example&nasip=example&mac=example&ssid="
# Synthetic field values only; same field layout and 492-byte response length as site diagnostics.
FULL_TARGET = c.PORTAL + "/eportal/index.jsp?wlanuserip=demo&wlanacname=demo&ssid=&nasip=demo&snmpagentip=&mac=demo&t=wireless-v2&url=demo&apmac=&nasid=demo&vid=demo&port=demo&nasportid=demo"
HTML = ('<html><script>window.location.href="' + FULL_TARGET + '";</script></html>').encode().ljust(492, b" ")
CFG = {"user": "test-user", "password": "a" * 256, "service": "宜宾移动", "profiles": []}

class Tests(unittest.TestCase):
    def test_portal(self):
        self.assertEqual(c.portal_url("http://probe.example/", TARGET), TARGET)
        self.assertIsNone(c.portal_url(c.PORTAL, TARGET.replace("10.23.2.4", "10.23.2.5")))
        self.assertIsNone(c.portal_url(c.PORTAL, TARGET.replace("10.23.2.4", "10.23.2.4@other.example")))
        self.assertIsNone(c.portal_url(c.PORTAL, "/eportal/index.jsp"))
        self.assertIsNone(c.portal_url(c.PORTAL, TARGET.replace("http:", "https:")))
    def test_payload(self):
        data = parse_qs(c.login_data(CFG, TARGET).decode(), keep_blank_values=True)
        self.assertEqual(data["queryString"], [TARGET.split("?", 1)[1]])
        self.assertEqual(data["service"], ["宜宾移动"])
        self.assertEqual(data["passwordEncrypt"], ["true"])
        self.assertEqual(data["operatorPwd"], [""])
    def test_probe_content(self):
        with patch.object(c, "fetch", return_value=(200, {}, b"<html>login</html>")):
            self.assertFalse(c.online(None))
        with patch.object(c, "fetch", return_value=(200, {}, b"Microsoft Connect Test")):
            self.assertTrue(c.online(None))
    def test_discover(self):
        with patch.object(c, "fetch", return_value=(302, {"Location": TARGET}, b"")):
            self.assertEqual(c.discover(None), TARGET)
    def test_observed_http_200_portal(self):
        with patch.object(c, "fetch", return_value=(200, {}, HTML)) as f:
            with self.assertLogs(c.LOG, level="INFO") as logs:
                self.assertEqual(c.discover(None), FULL_TARGET)
            self.assertEqual(f.call_args.args[1], "http://www.baidu.com/")
            self.assertIn("HTTP 200", logs.output[0])
            self.assertNotIn("wlanuserip", logs.output[0])

    def test_html_entity_and_escaped_slash(self):
        body = HTML.replace(b"&", b"&amp;").replace(b"/", b"\\/")
        self.assertEqual(c.body_portal_url("http://www.baidu.com/", body), FULL_TARGET)

    def test_body_not_valid_auth(self):
        for body in (HTML.replace(b"10.23.2.4", b"10.23.2.5"),
                     HTML.replace(b"10.23.2.4", b"10.23.2.4@other.example"),
                     HTML.replace(b"wlanuserip=demo", b"wlanuserip="),
                     HTML.replace(b"location", b"variable"),
                     b"<html>normal website</html>"):
            self.assertIsNone(c.body_portal_url("http://www.baidu.com/", body))

    def test_follow_trusted_intermediate_only(self):
        mid = c.PORTAL + "/eportal/redirector.jsp"
        with patch.object(c, "HTTP_PROBES", ("http://probe.example/",)), \
             patch.object(c, "fetch", side_effect=[(302, {"Location": mid}, b""), (200, {}, HTML)]) as f:
            self.assertEqual(c.discover(None), FULL_TARGET)
            self.assertEqual(f.call_args.args[1], mid)

    def test_do_not_follow_success_external_redirect(self):
        mid = c.PORTAL + "/eportal/redirectortosuccess.jsp"
        with patch.object(c, "HTTP_PROBES", (c.PORTAL + "/",)), \
             patch.object(c, "fetch", side_effect=[(302, {"Location": mid}, b""), (302, {"Location": "http://123.123.123.123/"}, b"")]) as f:
            self.assertIsNone(c.discover(None))
            self.assertEqual(f.call_count, 2)

    def test_intermediate_loop_terminates(self):
        mid = c.PORTAL + "/eportal/redirector.jsp"
        with patch.object(c, "HTTP_PROBES", (mid,)), \
             patch.object(c, "fetch", return_value=(302, {"Location": mid}, b"")) as f:
            self.assertIsNone(c.discover(None))
            self.assertEqual(f.call_count, 1)

    def test_full_auth_flow_from_200_page(self):
        calls = []
        def fake_fetch(client, url, data=None, headers=None):
            calls.append((url, data, headers))
            if url == "http://www.baidu.com/":
                return 200, {}, HTML
            if url == FULL_TARGET:
                return 200, {}, b"login form"
            if url == c.LOGIN:
                return 200, {}, b'{"result":"success"}'
            if any(u == c.LOGIN for u, _, _ in calls):
                return 200, {}, b"Microsoft Connect Test"
            return 0, {}, b""
        with patch.object(c, "fetch", side_effect=fake_fetch), \
             patch.object(c, "publish_status"), patch.object(c, "interruptible_sleep"), \
             patch.object(c, "restore_link") as restore:
            self.assertEqual(c.run(CFG, once=True), 0)
            restore.assert_not_called()
        post = [(u,d,h) for u,d,h in calls if d is not None]
        self.assertEqual(len(post), 1)
        self.assertEqual(post[0][0], c.LOGIN)
        fields = parse_qs(post[0][1].decode(), keep_blank_values=True)
        self.assertEqual(fields["queryString"], [urlsplit(FULL_TARGET).query])
        self.assertEqual(fields["password"], [CFG["password"]])

    def test_auth_only_fixed_portal(self):
        with patch.object(c, "fetch") as fetch:
            self.assertFalse(c.authenticate(None, CFG, "http://example.org/"))
            fetch.assert_not_called()
    def test_login_verification(self):
        with patch.object(c, "fetch", side_effect=[(200, {}, b""), (200, {}, b"")]) as fetch, patch.object(c, "online", return_value=False), patch.object(c, "interruptible_sleep"):
            self.assertFalse(c.authenticate(None, CFG, TARGET))
            self.assertEqual(fetch.call_args.args[1], c.LOGIN)
    def test_no_auth_without_redirect(self):
        with patch.object(c, "publish_status"), patch.object(c, "online", return_value=False), patch.object(c, "discover", return_value=None), patch.object(c, "authenticate") as auth, patch.object(c, "restore_link"):
            self.assertEqual(c.run(CFG, once=True), 1)
            auth.assert_not_called()
    def test_keep_windows_connection(self):
        with self.assertLogs(c.LOG,level="INFO") as logs:
            c.restore_link([])
        self.assertIn("保持 Windows 网卡及现有连接不变",logs.output[0])

    def test_stop_prevents_http_requests(self):
        with patch.object(c,"STOP_REQUESTED",return_value=True), patch.object(c.urllib.request,"Request") as req:
            with self.assertRaises(c.StopRequested):
                c.fetch(None,c.LOGIN,b"test")
            req.assert_not_called()

if __name__ == "__main__":
    unittest.main()
