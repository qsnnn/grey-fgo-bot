"""Initialise a new binding relay without overwriting an existing identity."""
import importlib.util
import os
from pathlib import Path
import secrets
import sys
from urllib.parse import urlsplit
from Crypto.PublicKey import RSA

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def initialize(common, origin):
    url = urlsplit(origin)
    if (url.scheme != 'https' or not url.hostname or url.username is not None
            or url.path not in ('', '/') or url.query or url.fragment):
        raise ValueError('Configure CONNECT_PUBLIC_ORIGIN as an HTTPS origin')
    target = common.DATA / 'agent.bin'
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    config = dict(origin='http://binding-web:6192', public_origin=origin.rstrip('/'),
                  token=secrets.token_urlsafe(48),
                  private_key=RSA.generate(3072).export_key().decode('ascii'))
    temporary = target.with_name('.init-' + secrets.token_hex(12))
    try:
        common.write_secret(temporary, config)
        os.link(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    print('Binding relay initialized.')


if __name__ == '__main__':
    os.umask(0o077)
    spec = importlib.util.spec_from_file_location('connect_common', ROOT/'connect-common.py')
    common = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(common)
    initialize(common, os.environ['CONNECT_PUBLIC_ORIGIN'])
