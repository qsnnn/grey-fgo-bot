"""DPAPI compatibility on Windows, authenticated file encryption on Linux."""
import os
from pathlib import Path
import stat
from Crypto.Cipher import AES
from Crypto.Random import get_random_bytes

MAGIC = b'QSFGO-AES1\x00'

def key_bytes():
    name=os.environ.get('FGO_CREDENTIAL_KEY_FILE')
    if not name: raise ValueError('Set FGO_CREDENTIAL_KEY_FILE to the private 32-byte state key')
    path=Path(name)
    if os.name != 'nt' and stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise ValueError('State key must not be readable by group or others (chmod 600)')
    key=path.read_bytes()
    if len(key)!=32: raise ValueError('State key must contain exactly 32 raw bytes')
    return key

def seal_portable(raw,key,purpose):
    nonce=get_random_bytes(12)
    cipher=AES.new(key,AES.MODE_GCM,nonce=nonce)
    cipher.update(MAGIC+purpose.encode())
    encrypted,tag=cipher.encrypt_and_digest(raw)
    return MAGIC+nonce+tag+encrypted

def open_portable(blob,key,purpose):
    if not blob.startswith(MAGIC) or len(blob)<len(MAGIC)+28: raise ValueError('Invalid encrypted envelope')
    offset=len(MAGIC)
    cipher=AES.new(key,AES.MODE_GCM,nonce=blob[offset:offset+12])
    cipher.update(MAGIC+purpose.encode())
    return cipher.decrypt_and_verify(blob[offset+28:],blob[offset+12:offset+28])

def protect(raw,purpose):
    if os.name=='nt' and not os.environ.get('FGO_CREDENTIAL_KEY_FILE'):
        import win32crypt
        return win32crypt.CryptProtectData(raw,purpose,None,None,None,1)
    return seal_portable(raw,key_bytes(),purpose)

def unprotect(blob,purpose):
    if blob.startswith(MAGIC): return open_portable(blob,key_bytes(),purpose)
    if os.name=='nt':
        import win32crypt
        return win32crypt.CryptUnprotectData(blob,None,None,None,1)[1]
    raise ValueError('Windows DPAPI data must be converted with the migration exporter')
