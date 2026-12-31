"""One Bilibili image card with the complete body and content-driven height."""
import math
import re
from pathlib import Path

import qrcode
from PIL import Image, ImageDraw, ImageFont, ImageOps
from astrbot_plugin_food_fgo.platform_paths import font_path

CARD_VERSION = 3
CARD_WIDTH = 960


def render_bundle(post, output, picture_loader):
    """Keep tall originals outside the bounded preview grid."""
    cache = {}
    def load(url):
        if url not in cache:
            cache[url] = picture_loader(url)
        return cache[url].copy()
    long_images = []
    for url in post.get("images", [])[:9]:
        picture = load(url)
        if picture.height >= picture.width * 2.5:
            long_images.append(url)
    card_post = dict(post, images=[u for u in post.get("images", []) if u not in long_images])
    render_card(card_post, output, load)
    parts = [str(Path(output).resolve())]
    for index, url in enumerate(long_images):
        picture = load(url)
        # Limit width only: never squeeze the poster into a short thumbnail.
        if picture.width > 1920:
            picture = picture.resize((1920, round(picture.height * 1920 / picture.width)), Image.Resampling.LANCZOS)
        target = Path(output).with_suffix(f".long-{index + 1}.jpg")
        partial = target.with_suffix(".tmp.jpg")
        picture.convert("RGB").save(partial, "JPEG", quality=93, optimize=True)
        partial.replace(target)
        parts.append(str(target.resolve()))
    return {"parts": parts}


def wrap(body, font, limit):
    for paragraph in re.sub(r"\n{3,}", "\n\n", body.replace("\r", "")).strip().split("\n"):
        line = ""
        for char in paragraph:
            if line and font.getlength(line + char) > limit:
                # Avoid orphan punctuation at the beginning/end of a line.
                if char in '，。！？；：、）》】”’…' or line[-1] in '（《【“‘':
                    yield line[:-1]
                    line = line[-1:]
                else:
                    yield line
                    line = ""
            line += char
        yield line


def source_url(post):
    for value in [post.get("url", ""), *post.get("links", [])]:
        if re.fullmatch(r"https://(?:t\.bilibili\.com/\d+|www\.bilibili\.com/video/BV[A-Za-z0-9]+/?)", value):
            return value
    return ""


def render_card(post, output, picture_loader):
    images = post.get("images", [])
    pictures = []
    for url in images[:9]:
        picture = picture_loader(url)
        picture.thumbnail((1920, 1920))
        pictures.append(picture)
    width, padding = CARD_WIDTH, 48
    body_font = ImageFont.truetype(str(font_path()), 30)
    title_font = ImageFont.truetype(str(font_path(bold=True)), 30)
    small_font = ImageFont.truetype(str(font_path()), 23)
    lines = list(wrap(str(post.get("text", "")), body_font, width - 2 * padding))
    clipped = len(images) > 9
    top = 150 + len(lines) * 44 + (28 if pictures and lines else 0)
    columns = 1 if len(pictures) == 1 else 2 if len(pictures) <= 4 else 3
    rows = math.ceil(len(pictures) / columns) if pictures else 0
    gap = 12
    image_height = 540 if pictures else 0
    if len(pictures) == 1:
        image_height = min(image_height, round(pictures[0].height * (width - 2 * padding) / pictures[0].width))
    height = max(390, top + image_height + 128)
    canvas = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(canvas)
    avatar = None
    if post.get("avatar"):
        try:
            avatar = picture_loader(post["avatar"])
        except (OSError, ValueError):
            pass
    if avatar is not None:
        avatar = ImageOps.fit(avatar, (72, 72))
        mask = Image.new("L", (72, 72))
        ImageDraw.Draw(mask).ellipse((0, 0, 71, 71), fill=255)
        canvas.paste(avatar, (padding, 42), mask)
    else:
        draw.ellipse((padding, 42, padding + 72, 114), fill="#fce7ef")
        draw.text((padding + 19, 53), "命", font=title_font, fill="#e45e91")
    draw.text((138, 40), str(post.get("author") or "命运-冠位指定")[:18], font=title_font, fill="#ed6c98")
    published = str(post.get("published", "")).replace("B 站官号动态 · ", "")
    draw.text((138, 85), published[:32], font=small_font, fill="#8792a2")
    draw.rounded_rectangle((782, 48, 912, 88), radius=10, fill="#fff0f5")
    draw.text((795, 51), "官号动态", font=small_font, fill="#d55c8b")
    for index, line in enumerate(lines):
        draw.text((padding, 144 + index * 44), line, font=body_font, fill="#303641")
    if pictures:
        cell_width = (width - 2 * padding - gap * (columns - 1)) // columns
        cell_height = (image_height - gap * (rows - 1)) // rows
        for index, picture in enumerate(pictures):
            x = padding + index % columns * (cell_width + gap)
            y = top + index // columns * (cell_height + gap)
            draw.rounded_rectangle((x, y, x + cell_width, y + cell_height), radius=8, fill="#f5f6f8")
            thumb = ImageOps.contain(picture, (cell_width, cell_height))
            canvas.paste(thumb, (x + (cell_width - thumb.width) // 2, y + (cell_height - thumb.height) // 2))
    footer_y = height - 104
    draw.line((padding, footer_y, width - padding, footer_y), fill="#edf0f4", width=2)
    link = source_url(post)
    note = "其余配图请扫码查看原动态" if clipped else "扫码查看原动态"
    draw.text((padding, footer_y + 20), note if link else "来源：哔哩哔哩 · 命运-冠位指定", font=small_font, fill="#8792a2")
    if link:
        draw.text((padding, footer_y + 54), link.removeprefix("https://"), font=small_font, fill="#adb5c1")
        qr = qrcode.QRCode(box_size=2, border=2)
        qr.add_data(link)
        qr.make(fit=True)
        qr_image = qr.make_image(fill_color="#475164", back_color="white").convert("RGB")
        canvas.paste(qr_image, (width - padding - qr_image.width, footer_y + 9))
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    partial = output.with_suffix(".tmp.png")
    canvas.save(partial, format="PNG", optimize=True)
    partial.replace(output)
    return {"width": width, "height": height, "clipped": clipped, "pictures": len(pictures)}
