"""Validate links before they are sent to QQ users."""
import ipaddress
from urllib.parse import urlsplit

def public_https_url(value):
    if not isinstance(value, str): return False
    try:
        parsed=urlsplit(value)
        hostname=parsed.hostname
        if parsed.scheme!='https' or not hostname or parsed.username or parsed.password: return False
        if parsed.port is not None and not 1<=parsed.port<=65535: return False
        hostname=hostname.rstrip('.').lower()
        try: return ipaddress.ip_address(hostname).is_global
        except ValueError:
            return '.' in hostname and not hostname.endswith(('.localhost','.local','.internal'))
    except ValueError:
        return False
