"""QQ-scoped credentials protected by the current Windows user's DPAPI key."""

import hashlib
import json
import time
from pathlib import Path
from uuid import uuid4

from .secret_store import protect, unprotect


class AccountStore:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def _path(self, member):
        if not member:
            raise ValueError('Missing QQ sender')
        return self.directory / (hashlib.sha256(member.encode()).hexdigest() + '.bin')

    def choose_server(self, member, server):
        if server not in {'ios', 'android'}:
            raise ValueError('Unsupported game server')
        record = self.load(member) or {'member': member}
        if record.get('server') != server:
            record.pop('game_session', None)
        record['server'] = server
        record['status'] = '已选择国服 ' + ('iOS' if server == 'ios' else '安卓') + '，请发送账号密码完成绑定。'
        record['updated_at'] = time.time()
        try:
            self._write(member, record)
        finally:
            record.clear()

    def save(self, member, account, password, server=None):
        previous = self.load(member) or {}
        server = server or previous.get('server')
        previous.clear()
        if server not in {'ios', 'android'}:
            raise ValueError('Choose the game server before binding')
        self._write(member, {'member': member, 'account': account, 'password': password,
                             'server': server,
                             'status': '账号密码已保存，等待首次登录。', 'updated_at': time.time()})

    def _write(self, member, record):
        payload = json.dumps(record, ensure_ascii=False).encode()
        encrypted = protect(payload, 'FGO QQ binding')
        destination = self._path(member)
        temporary = destination.with_suffix('.' + uuid4().hex + '.tmp')
        try:
            temporary.write_bytes(encrypted)
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)

    def load(self, member):
        path = self._path(member)
        if not path.exists():
            return None
        plaintext = unprotect(path.read_bytes(), 'FGO QQ binding')
        payload = json.loads(plaintext)
        if payload.get('member') != member:
            raise ValueError('QQ binding mismatch')
        if not payload.get('server'):
            legacy_server = payload.get('game_session', {}).get('server')
            if legacy_server in {'ios', 'android'}:
                payload['server'] = legacy_server
        return payload

    def delete(self, member):
        self._path(member).unlink(missing_ok=True)

    def set_status(self, member, status):
        record = self.load(member)
        if record is not None:
            record['status'] = status
            record['updated_at'] = time.time()
            try:
                self._write(member, record)
            finally:
                record.clear()
