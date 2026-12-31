import re
import subprocess
import time


def exchange(adb, serial, templates, android_user=0, *, expected_uid=None, verify_only=False,
             authenticated_login=False):
    """Exchange one apple in the already signed-in CN client."""
    import cv2
    import numpy as np

    if not authenticated_login and not re.fullmatch(r'[0-9]{12}', expected_uid or ''):
        return '兑换账号还没有登记游戏 UID，本次未兑换。'
    uid_reference = None
    if not authenticated_login:
        uid_reference = cv2.imread(str(templates / f'uid-{expected_uid}.png'), cv2.IMREAD_GRAYSCALE)
    if not authenticated_login and uid_reference is None:
        return '兑换账号还没有登记游戏内 UID 画面，本次未兑换。'

    def device(*args):
        return subprocess.check_output(
            [str(adb), '-s', serial, *args], timeout=5,
            stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
        )

    def frame():
        raw = device('exec-out', 'screencap', '-p')
        screen = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if screen is None:
            raise RuntimeError('Cannot read emulator screenshot')
        height, width = screen.shape[:2]
        if abs(width / height - 16 / 9) > 0.02:
            raise RuntimeError('Expected 16:9 emulator display')
        return cv2.resize(screen, (1280, 720)), width, height

    def find(name, roi, minimum=0.79, seconds=4):
        image = cv2.imdecode(np.fromfile(templates / f'{name}.png', np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise RuntimeError('Missing reference image')
        x, y, width, height = roi
        deadline = time.monotonic() + seconds
        while True:
            screen, actual_width, actual_height = frame()
            scores = cv2.matchTemplate(screen[y:y+height, x:x+width], image, cv2.TM_CCOEFF_NORMED)
            _, score, _, point = cv2.minMaxLoc(scores)
            if score >= minimum:
                return ((x + point[0] + image.shape[1] // 2) * actual_width // 1280,
                        (y + point[1] + image.shape[0] // 2) * actual_height // 720)
            if time.monotonic() >= deadline:
                return None
            time.sleep(0.25)

    def tap(x, y):
        if not game_is_foreground():
            raise RuntimeError('Bound FGO activity is no longer in the foreground')
        device('shell', 'input', 'tap', str(x), str(y))

    def game_is_foreground():
        activities = device('shell', 'dumpsys', 'activity', 'activities').decode('utf-8', 'replace')
        return re.search(rf'topResumedActivity=.*\bu{android_user} com\.bilibili\.fatego/', activities)

    def verify_uid():
        if not find('own-uid', (542, 413, 204, 64), 0.90, seconds=0):
            menu = None
            if find('terminal-log', (478, 624, 101, 90), 0.86, seconds=2):
                menu = find('terminal-menu', (1105, 604, 163, 102), 0.90, seconds=2)
            if menu:
                tap(*menu)
                friends = find('friends', (920, 545, 106, 130), 0.88)
                if not friends:
                    return False
                tap(*friends)
            if not find('friends-close', (5, 0, 176, 91), 0.89, seconds=18):
                return False
            _, width, height = frame()
            tap(305 * width // 1280, 130 * height // 720)
        if not find('own-uid', (542, 413, 204, 64), 0.90):
            return False
        screen, _, _ = frame()
        observed = cv2.cvtColor(screen[501:541, 500:785], cv2.COLOR_BGR2GRAY) < 65
        reference = uid_reference < 65
        if observed.shape != reference.shape or not reference.any():
            return False
        match = np.count_nonzero(observed & reference) / np.count_nonzero(observed | reference)
        if match < 0.985:
            return False
        close = find('friends-close', (5, 0, 176, 91), 0.89)
        if not close:
            return False
        tap(*close)
        return True

    if not game_is_foreground():
        current = device('shell', 'am', 'get-current-user').decode().strip()
        if current != str(android_user):
            users = device('shell', 'cmd', 'user', 'list', '-v').decode('utf-8', 'replace')
            if re.search(rf'\bid={android_user}, .*?\btype=profile\.', users):
                device('shell', 'am', 'start-user', '-w', str(android_user))
            else:
                device('shell', 'am', 'switch-user', str(android_user))
                deadline = time.monotonic() + 12
                while device('shell', 'am', 'get-current-user').decode().strip() != str(android_user):
                    if time.monotonic() >= deadline:
                        return '未能切换到绑定的模拟器用户，本次未兑换。'
                    time.sleep(0.4)
        device('shell', 'am', 'start', '--user', str(android_user), '-n',
               'com.bilibili.fatego/.UnityPlayerNativeActivity')
    if not authenticated_login and not verify_uid():
        return '游戏内 UID 核对失败，本次未兑换。'
    if not find('terminal-log', (478, 624, 101, 90), 0.86, seconds=15):
        return '未识别到 FGO 终端，本次未兑换。'
    if not game_is_foreground():
        return '未能确认绑定用户的 FGO 正在前台，未兑换。'
    ap = find('ap', (125, 655, 81, 65))
    if not ap:
        return '未识别到 FGO 终端的 AP 按钮，本次未兑换。'
    tap(*ap)
    if not find('sapling', (843, 610, 47, 44), 0.74):
        return '未识别到青铜树苗兑换入口，本次未兑换。'
    if verify_only:
        return '已打开青铜树苗兑换入口，未提交兑换。'
    if find('zero', (878, 617, 62, 37), seconds=0):
        _, width, height = frame()
        tap(640 * width // 1280, 618 * height // 720)
        return '当前可兑换数量为 0，本次未兑换。'
    _, width, height = frame()
    tap(887 * width // 1280, 620 * height // 720)
    confirm = find('confirm', (687, 552, 254, 85), 0.88)
    if not confirm or not find('exchange-quantity-one', (952, 454, 83, 62), 0.95):
        return '未确认兑换数量为 1，本次未提交兑换。'
    tap(*confirm)
    if find('exchange-success-one', (497, 203, 285, 97), 0.92, seconds=10):
        close = find('success', (500, 524, 282, 72), 0.85, seconds=2)
        if close:
            tap(*close)
        return '已到账 1 个青铜果实。'
    return '已提交兑换，但未能核实结果。请先在游戏里核对。'
