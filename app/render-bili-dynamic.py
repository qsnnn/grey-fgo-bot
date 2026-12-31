"""Render a local preview from a dynamic's original body and image URLs."""

import argparse
import io
import json
import sys
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen
from PIL import Image, ImageOps
from bili_card_renderer import render_bundle


def original_picture(url):
    original = url.split("@", 1)[0]
    if original.startswith("http://"):
        original = "https://" + original[7:]
    parsed = urlsplit(original)
    if parsed.scheme != "https" or parsed.hostname not in {
        "i0.hdslb.com", "i1.hdslb.com", "i2.hdslb.com",
    } or not parsed.path.startswith("/bfs/"):
        raise ValueError("Expected an original Bilibili image URL")
    with urlopen(original, timeout=15) as response:
        data = response.read(24 * 1024 * 1024 + 1)
    if len(data) > 24 * 1024 * 1024:
        raise ValueError("Bilibili image exceeds the download limit")
    with Image.open(io.BytesIO(data)) as picture:
        if picture.width * picture.height > 40_000_000:
            raise ValueError("Bilibili image exceeds the pixel limit")
        return ImageOps.exif_transpose(picture).convert("RGB")


def render(post, output):
    return render_bundle(post, output, original_picture)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(render(json.loads(sys.stdin.buffer.read().decode("utf-8-sig")), args.output)))
