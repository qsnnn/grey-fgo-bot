"""Serialize game session changes across the bot and web binding agent."""
import contextlib
import hashlib
import os
if os.name=='nt':
    import msvcrt
else:
    import fcntl
import time


@contextlib.contextmanager
def account_operation_lock(root, member, account=None):
    """Lock the QQ record, then the underlying account (also across different QQs)."""
    from .account_store import AccountStore
    root = __import__('pathlib').Path(root)
    digest = hashlib.sha256(member.encode()).hexdigest()
    with operation_lock(root / 'game-locks' / ('member-' + digest + '.lock')):
        if account is None:
            record = AccountStore(root / 'fgo-credentials').load(member) or {}
            account = str(record.get('account', ''))
            record.clear()
        account = str(account).strip().casefold()
        # Include both platforms: their SDK login session can also invalidate one another.
        digest = hashlib.sha256(('account:' + account if account else 'member:' + member).encode()).hexdigest()
        account = ''
        with operation_lock(root / 'game-locks' / ('account-' + digest + '.lock')):
            yield


@contextlib.contextmanager
def operation_lock(path, timeout=500):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as handle:
        if handle.seek(0, 2) == 0:
            handle.write(b'0')
            handle.flush()
        deadline = time.monotonic() + timeout
        while True:
            handle.seek(0)
            try:
                if os.name=='nt': msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else: fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError('Game operation queue timeout')
                time.sleep(0.2)
        try:
            yield
        finally:
            handle.seek(0)
            if os.name=='nt': msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else: fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
