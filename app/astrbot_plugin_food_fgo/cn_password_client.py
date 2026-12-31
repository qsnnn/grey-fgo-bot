"""Compatibility with the official SDK's observed RSA refresh response."""

from fgo_local_exporter.errors import ExportError
from fgo_local_exporter.protocol import GameClient
from .api_verification import FreshVerificationChallengeRequired


class PasswordGameClient(GameClient):
    @staticmethod
    def _password_encrypt_candidate(password, result):
        normalized = dict(result)
        if 'cipher_key' not in normalized and 'rsa_key' in normalized:
            normalized['cipher_key'] = normalized['rsa_key']
        try:
            return GameClient._password_encrypt_candidate(password, normalized)
        finally:
            normalized.clear()

    def authenticate_password(self, account, password, canceled=None, challenge_callback=None):
        if not isinstance(account, str) or not 1 <= len(account) <= 256:
            raise ExportError('PASSWORD_INPUT_INVALID')
        verification = None
        ciphertext = None
        try:
            ciphertext = self._password_cipher_candidate(password, canceled)
            retried = False
            refreshes = set()
            challenges = 0
            for _ in range(9):
                result = self._password_login_candidate(account, ciphertext, canceled, verification)
                if canceled and canceled():
                    raise ExportError('PASSWORD_LOGIN_CANCELLED')
                code = str(result.get('code'))
                if code == '-662':
                    key_version = (result.get('rsa_key') or result.get('cipher_key'), result.get('hash'))
                    if key_version in refreshes or len(refreshes) >= 3:
                        raise ExportError('PASSWORD_CIPHER_FAILED')
                    refreshes.add(key_version)
                    # The SDK supplies rsa_key here; keep the official verification
                    # proof when retrying this same login with the refreshed key.
                    ciphertext = self._password_encrypt_candidate(password, result)
                    continue
                if code == '60010' and not retried:
                    retried = True
                    ciphertext = self._password_cipher_candidate(password, canceled)
                    continue
                if (code in {'200000', '200001', '200005', '200006', '200007'}
                        and challenge_callback and challenges < 2):
                    challenges += 1
                    if verification:
                        verification.clear()
                    callback=challenge_callback
                    for attempt in range(3):
                        try:
                            verification = self._password_geetest_candidate(canceled, callback, code)
                            break
                        except FreshVerificationChallengeRequired as retry:
                            callback=retry.callback
                    else:
                        raise ExportError('PASSWORD_VERIFICATION_REQUIRED')
                    # Human verification can outlive the SDK's short cipher salt.
                    # Obtain a fresh salt BEFORE the first submission of its proof.
                    ciphertext = self._password_cipher_candidate(password, canceled)
                    continue
                return self._password_authorized_candidate(result)
            raise ExportError('PASSWORD_LOGIN_FAILED')
        finally:
            if verification:
                verification.clear()
            password = ciphertext = None
