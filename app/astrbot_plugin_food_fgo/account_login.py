"""Operate the official Bilibili password form in the shared MuMu client."""

import re
from pathlib import Path
import shlex
import subprocess
import time
import xml.etree.ElementTree as ET


class LoginIncomplete(RuntimeError):
    pass


class EmulatorLogin:
    def __init__(self, adb, serial, templates):
        self.adb = str(adb)
        self.serial = serial
        self.templates = templates

    def device(self, *args):
        return subprocess.check_output(
            [self.adb, '-s', self.serial, *args], timeout=10,
            stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
        )

    def nodes(self):
        self.device('shell', 'rm', '-f', '/sdcard/fgo-login-ui.xml')
        # Some MuMu builds exit 139 after successfully writing the hierarchy.
        subprocess.run(
            [self.adb, '-s', self.serial, 'shell', 'uiautomator', 'dump', '/sdcard/fgo-login-ui.xml'],
            timeout=12, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            try:
                raw = self.device('shell', 'cat', '/sdcard/fgo-login-ui.xml')
                return list(ET.fromstring(raw).iter('node'))
            except (subprocess.CalledProcessError, ET.ParseError):
                return []
        finally:
            self.device('shell', 'rm', '-f', '/sdcard/fgo-login-ui.xml')

    def ensure_ready(self):
        try:
            if (self.device('get-state').strip() == b'device'
                    and self.device('shell', 'getprop', 'sys.boot_completed').strip() == b'1'):
                return
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            pass
        launcher = Path(self.adb).with_name('mumu-cli.exe')
        if not launcher.is_file():
            raise LoginIncomplete('模拟器未连接，找不到本机 MuMu 启动程序。')
        subprocess.run(
            [str(launcher), 'control', '-v', '0', 'launch'], timeout=20,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW, check=True,
        )
        deadline = time.monotonic() + 100
        while time.monotonic() < deadline:
            try:
                subprocess.run(
                    [self.adb, 'connect', self.serial], timeout=5,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                if self.device('shell', 'getprop', 'sys.boot_completed').strip() == b'1':
                    return
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                pass
            time.sleep(2)
        raise LoginIncomplete('MuMu 启动等待超时，请检查模拟器窗口。')

    def tap(self, node):
        activity = self.device('shell', 'dumpsys', 'activity', 'activities').decode('utf-8', 'replace')
        if not re.search(r'topResumedActivity=.*\bu0 com\.bilibili\.fatego/', activity):
            raise LoginIncomplete('官方登录界面已离开前台。')
        if node.get('package') != 'com.bilibili.fatego':
            raise LoginIncomplete('登录界面所属应用不符。')
        bounds = re.fullmatch(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]', node.get('bounds', ''))
        if not bounds:
            raise LoginIncomplete('无法定位官方登录控件。')
        x1, y1, x2, y2 = map(int, bounds.groups())
        self.device('shell', 'input', 'tap', str((x1+x2)//2), str((y1+y2)//2))
        time.sleep(0.5)

    def fill(self, node, value):
        if not value.isascii() or any(ord(char) < 32 for char in value) or '%s' in value:
            raise LoginIncomplete('当前输入方式暂不支持此账号或密码中的字符。')
        self.tap(node)
        self.device('shell', 'input', 'keycombination', '113', '29')
        self.device('shell', 'input', 'keyevent', '67')
        # Android input consumes %s as a space. Quote the entire shell argument.
        self.device('shell', 'input text ' + shlex.quote(value.replace(' ', '%s')))

    def submit_password(self, button):
        # Observe official toast feedback before it disappears. Dumps are too slow
        # to observe this notification on MuMu.
        listener = subprocess.Popen(
            [self.adb, '-s', self.serial, 'shell', 'uiautomator', 'events'],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        try:
            time.sleep(1)
            self.tap(button)
            try:
                output = listener.communicate(timeout=5)[0]
            except subprocess.TimeoutExpired:
                listener.terminate()
                output = listener.communicate(timeout=4)[0]
        finally:
            if listener.poll() is None:
                listener.kill()
                listener.wait(timeout=3)
        for line in output.decode('utf-8', 'replace').splitlines():
            if 'NOTIFICATION_STATE_CHANGED' not in line:
                continue
            if '账号或密码错误' in line or '密码错误' in line:
                raise LoginIncomplete('官方提示账号或密码错误，请在私聊重新发送「绑定兑换」和正确的账号密码。')
            if '网络异常' in line or '网络连接失败' in line:
                raise LoginIncomplete('官方登录网络连接失败，请稍后重试。')
            if '验证码' in line or '安全验证' in line:
                raise LoginIncomplete('官方要求验证，请在模拟器完成验证后重新发起兑换。')

    def match(self, name, threshold=0.89):
        import cv2
        import numpy as np
        path = self.templates / (name + '.png')
        if not path.is_file():
            return None
        reference = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
        screen = cv2.imdecode(np.frombuffer(self.device('exec-out', 'screencap', '-p'), np.uint8), cv2.IMREAD_COLOR)
        if screen is None or abs(screen.shape[1]/screen.shape[0] - 16/9) > 0.02:
            raise LoginIncomplete('模拟器画面比例异常。')
        height, width = screen.shape[:2]
        screen = cv2.resize(screen, (1280, 720))
        _, score, _, point = cv2.minMaxLoc(cv2.matchTemplate(screen, reference, cv2.TM_CCOEFF_NORMED))
        if score < threshold:
            return None
        return ((point[0]+reference.shape[1]//2)*width//1280,
                (point[1]+reference.shape[0]//2)*height//720)

    def tap_match(self, name):
        point = self.match(name)
        if point:
            self.device('shell', 'input', 'tap', *map(str, point))
            time.sleep(0.7)
        return bool(point)

    def login(self, account, password):
        self.ensure_ready()
        activity = self.device('shell', 'dumpsys', 'activity', 'activities').decode('utf-8', 'replace')
        if not re.search(r'topResumedActivity=.*\bu0 com\.bilibili\.fatego/', activity):
            self.device('shell', 'am', 'start', '--user', '0', '-n',
                        'com.bilibili.fatego/.UnityPlayerNativeActivity')
            time.sleep(2)
        submitted = False
        submitted_at = None
        navigated = False
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            nodes = self.nodes()
            by_id = {n.get('resource-id', '').split('/')[-1]: n for n in nodes}
            labels = {n.get('text', ''): n for n in nodes if n.get('text')}
            if 'et_gsc_account' in by_id and 'et_gsc_account_pwd' in by_id:
                if submitted:
                    if time.monotonic() - submitted_at < 35:
                        time.sleep(2)
                        continue
                    raise LoginIncomplete('官方登录未完成，请在模拟器检查密码或完成官方验证。')
                self.fill(by_id['et_gsc_account'], account)
                self.fill(by_id['et_gsc_account_pwd'], password)
                self.device('shell', 'input', 'keyevent', '4')
                fresh = {n.get('resource-id', '').split('/')[-1]: n for n in self.nodes()}
                self.submit_password(fresh['tv_gsc_account_login'])
                submitted = True
                submitted_at = time.monotonic()
                time.sleep(5)
                continue
            if 'tv_gs_dialog_onekey_submit' in by_id:
                text = by_id.get('tv_gs_dialog_onekey_content', {}).get('text', '')
                if '隐私' in text and '协议' in text:
                    self.tap(by_id['tv_gs_dialog_onekey_submit'])
                    continue
                raise LoginIncomplete('官方弹窗需要在模拟器内确认。')
            switch = by_id.get('tv_gsc_record_login_change')
            if switch is None:
                switch = labels.get('切换其他账号')
            if switch is not None:
                self.tap(switch)
                continue
            if 'iv_gsc_account_login' in by_id:
                self.tap(by_id['iv_gsc_account_login'])
                continue
            if submitted and self.match('terminal-log', 0.86):
                return
            if self.match('personal-heading') and self.tap_match('game-back'):
                continue
            if not submitted and self.match('terminal-log', 0.86) and not navigated:
                if not self.tap_match('terminal-menu'):
                    raise LoginIncomplete('未找到终端菜单。')
                time.sleep(1)
                self.device('shell', 'input', 'tap', '1717', '893')
                time.sleep(3)
                for _ in range(5):
                    self.device('shell', 'input', 'swipe', '1460', '940', '1460', '285', '600')
                    time.sleep(0.5)
                if not self.tap_match('return-title'):
                    raise LoginIncomplete('未找到返回标题画面按钮。')
                if not self.tap_match('return-title-confirm'):
                    raise LoginIncomplete('未找到返回标题确认框。')
                self.device('shell', 'input', 'tap', '1260', '844')
                navigated = True
                continue
            if self.tap_match('loading-touch'):
                continue
            if self.match('title-region'):
                self.device('shell', 'input', 'tap', '960', '900')
                time.sleep(2)
                continue
            if self.match('friend-points-heading') and self.tap_match('friend-points-close'):
                continue
            # Both the announcement and game guide use Unity's same close asset.
            if 'unitySurfaceView' in by_id and self.tap_match('notice-close'):
                continue
            time.sleep(2)
        raise LoginIncomplete('官方登录等待超时，请查看模拟器。')
