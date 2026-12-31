import unittest
from astrbot_plugin_food_fgo.public_url import public_https_url

class PublicLinkTests(unittest.TestCase):
    def test_rejects_private_and_invalid_links(self):
        for value in (None,'http://127.0.0.1:8080/connect#x','https://127.0.0.1/connect',
                      'https://localhost/connect','https://a.local/connect','https://[::1]/connect',
                      'https://192.0.2.1/connect','https://10.0.0.1/connect','https://192.168.1.1/connect',
                      'https://user:password@example.com/connect','https://example.com:invalid/connect'):
            with self.subTest(value=value): self.assertFalse(public_https_url(value))
    def test_accepts_public_https(self):
        for value in ('https://example.net/connect#ticket','https://1.1.1.1/connect#ticket'):
            with self.subTest(value=value): self.assertTrue(public_https_url(value))

if __name__=='__main__': unittest.main()
