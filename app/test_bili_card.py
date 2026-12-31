import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont
from bili_card_renderer import render_card, render_bundle, source_url, wrap
from astrbot_plugin_food_fgo.platform_paths import font_path


class BiliCardTests(unittest.TestCase):
    def test_bundle_keeps_long_poster_readable_and_loads_once(self):
        with tempfile.TemporaryDirectory() as folder:
            calls = []
            def load(url):
                calls.append(url)
                return Image.new('RGB', (800, 5808), 'skyblue')
            result = render_bundle({'text': '完整动态正文', 'images': ['poster']}, Path(folder) / 'card.png', load)
            self.assertEqual(len(result['parts']), 2)
            self.assertEqual(calls, ['poster'])
            with Image.open(result['parts'][1]) as picture:
                self.assertEqual(picture.size, (800, 5808))
            with Image.open(result['parts'][0]) as card:
                self.assertLess(card.height, 500)

    def test_ordinary_post_stays_one_message(self):
        with tempfile.TemporaryDirectory() as folder:
            result = render_bundle({'text': '动态', 'images': ['landscape']}, Path(folder) / 'card.png',
                                   lambda _: Image.new('RGB', (800, 450)))
            self.assertEqual(len(result['parts']), 1)

    def test_body_beyond_old_character_limit_is_not_cut(self):
        text = '御主的完整正文。' * 2500 + '最后一段也要保留。'
        font = ImageFont.truetype(str(font_path()), 30)
        self.assertEqual(''.join(wrap(text, font, 864)), text)

    def test_long_body_is_complete_in_one_growing_image(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / 'card.png'
            post = {'author': '命运-冠位指定', 'text': '御主，活动开始！' * 500,
                    'images': ['poster'] * 12, 'url': 'https://t.bilibili.com/1272729381157994515'}
            original_text = ImageDraw.ImageDraw.text
            drawn = []
            def record(draw, xy, text, *args, **kwargs):
                if kwargs.get('fill') == '#303641':
                    drawn.append(text)
                return original_text(draw, xy, text, *args, **kwargs)
            with patch.object(ImageDraw.ImageDraw, 'text', record):
                result = render_card(post, output, lambda _: Image.new('RGB', (2667, 1500), '#7b9ed1'))
            with Image.open(output) as card:
                self.assertEqual(card.width, 960)
                self.assertGreater(card.height, 1440)
            self.assertEqual(''.join(drawn), post['text'])
            self.assertTrue(result['clipped'])
            self.assertEqual(result['pictures'], 9)
            self.assertFalse(output.with_suffix('.tmp.png').exists())

    def test_text_only_and_tall_picture_are_supported(self):
        with tempfile.TemporaryDirectory() as folder:
            for images in ([], ['comic']):
                result = render_card({'text': '今日更新\n\n欢迎御主查看', 'images': images},
                                     Path(folder) / 'card.png', lambda _: Image.new('RGB', (200, 4000)))
                self.assertFalse(result['clipped'])
                self.assertLessEqual(result['height'], 1440)

    def test_qr_uses_only_canonical_public_bilibili_link(self):
        self.assertEqual(source_url({'links': ['https://evil.example', 'https://t.bilibili.com/123']}),
                         'https://t.bilibili.com/123')
        self.assertEqual(source_url({'url': 'file:///secret'}), '')


if __name__ == '__main__':
    unittest.main()
