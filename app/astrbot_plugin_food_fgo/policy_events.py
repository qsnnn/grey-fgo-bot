"""Private cross-process commit notifications; SQLite remains authoritative."""
import os
import json
from pathlib import Path
import socket
import stat
import secrets
import threading

def event_path(database):
    return Path(database).with_suffix('.events.sock' if hasattr(socket,'AF_UNIX') else '.events.json')

def notify_commit(database):
    path=event_path(database)
    if not path.exists(): return
    try:
        unix=hasattr(socket,'AF_UNIX')
        if unix: destination=str(path);message=b'changed'
        else:
            locator=json.loads(path.read_text())
            destination=('127.0.0.1',int(locator['port']));message=bytes.fromhex(locator['token'])
        with socket.socket(socket.AF_UNIX if unix else socket.AF_INET,socket.SOCK_DGRAM) as client:
            client.setblocking(False)
            client.sendto(message,destination)
    except (OSError,ValueError,KeyError,TypeError,OverflowError):
        # Notifications cannot make a committed business operation fail.
        pass

class PolicyEvents:
    def __init__(self,database):
        self.path=event_path(database)
        self.condition=threading.Condition()
        self.version=0
        self.stopped=False
        self.unix=hasattr(socket,'AF_UNIX')
        if self.path.exists():
            if self.path.is_symlink(): raise ValueError('Unexpected event socket path')
            if self.unix and not stat.S_ISSOCK(self.path.stat().st_mode): raise ValueError('Unexpected event socket path')
            if not self.unix and json.loads(self.path.read_text()).get('kind')!='qs-policy-events-v1': raise ValueError('Unexpected event locator')
            self.path.unlink()
        self.socket=socket.socket(socket.AF_UNIX if self.unix else socket.AF_INET,socket.SOCK_DGRAM)
        self.socket.bind(str(self.path) if self.unix else ('127.0.0.1',0))
        self.message=b'changed' if self.unix else secrets.token_bytes(24)
        if not self.unix:
            self.path.write_text(json.dumps({'kind':'qs-policy-events-v1','port':self.socket.getsockname()[1],'token':self.message.hex()}))
        if os.name!='nt': self.path.chmod(0o600)
        self.socket.settimeout(.5)
        self.thread=threading.Thread(target=self._listen,daemon=True)
        self.thread.start()

    def _listen(self):
        while not self.stopped:
            try:
                if self.socket.recv(64)!=self.message: continue
            except socket.timeout: continue
            except OSError: break
            with self.condition:
                self.version+=1
                self.condition.notify_all()

    def wait(self,version,timeout):
        with self.condition:
            self.condition.wait_for(lambda:self.stopped or self.version!=version,timeout)
            return self.version

    def close(self):
        with self.condition:
            if self.stopped: return
            self.stopped=True
            self.condition.notify_all()
        self.socket.close()
        self.thread.join(timeout=2)
        self.path.unlink(missing_ok=True)
