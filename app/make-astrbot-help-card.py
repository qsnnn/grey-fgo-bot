from pathlib import Path
import re
import subprocess
from PIL import Image, ImageDraw, ImageFont
from astrbot_plugin_food_fgo.platform_paths import font_path

root = Path(__file__).resolve().parent
lines = subprocess.check_output(['node', str(root / 'astrbot-bridge.mjs'), '--help-text'], encoding='utf-8').splitlines()
regular, bold = str(font_path()), str(font_path(bold=True))
title = ImageFont.truetype(bold, 51)
subtitle = ImageFont.truetype(regular, 27)
heading = ImageFont.truetype(bold, 40)
body = ImageFont.truetype(regular, 31)
note_font = ImageFont.truetype(regular, 26)
label = ImageFont.truetype(bold, 23)
width = 900
measure = ImageDraw.Draw(Image.new('RGB', (1, 1)))


def wrap(text, font, limit):
    result, current = [], ''
    for char in text:
        if current and measure.textlength(current + char, font=font) > limit:
            result.append(current)
            current = ''
        current += char
    return result + [current]


sections = []
for line in lines[2:]:
    if not line:
        continue
    command = re.fullmatch(r'(\d+)\. (.+)', line)
    if command:
        number, text = command.groups()
        sections[-1]['commands'].append((number, wrap(text, body, 660)))
    elif line.startswith('说明：'):
        sections[-1]['notes'].append(wrap(line.removeprefix('说明：'), note_font, 712))
    else:
        sections.append({'name': line.split(' ', 1)[-1], 'commands': [], 'notes': []})

for section in sections:
    commands_height = sum(max(54, len(text) * 42 + 12) for _, text in section['commands'])
    notes_height = 24 + sum(len(text) * 36 + 8 for text in section['notes']) if section['notes'] else 0
    section['height'] = 80 + 18 + commands_height + notes_height + 20

height = 246 + sum(section['height'] + 28 for section in sections) + 24
canvas = Image.new('RGB', (width, height), '#F0EEE6')
draw = ImageDraw.Draw(canvas)
draw.rounded_rectangle((43, 32, 857, 208), 25, fill='#184B42')
draw.text((74, 57), '青石小魔头指令', font=title, fill='#FBFAF5')
draw.text((76, 139), '在 QQ 群里 @青石小魔头，再发下面的指令。', font=subtitle, fill='#DDE9D9')

y = 246
for section in sections:
    bottom = y + section['height']
    accent = '#94533E' if section['name'] == '美食' else '#245E58'
    draw.rounded_rectangle((43, y, 857, bottom), 20, fill='#FBFAF5', outline='#D7DBD1', width=2)
    draw.rounded_rectangle((43, y, 857, y + 80), 20, fill=accent)
    draw.rectangle((43, y + 48, 857, y + 80), fill=accent)
    draw.text((77, y + 12), section['name'], font=heading, fill='#FFFFFF')
    row_y = y + 98
    for number, text in section['commands']:
        draw.rounded_rectangle((76, row_y + 4, 126, row_y + 41), 12, fill='#EDEDE2')
        draw.text((101, row_y + 21), number, font=label, fill='#3A5650', anchor='mm')
        for i, part in enumerate(text):
            draw.text((151, row_y + i * 42), part, font=body, fill='#182D28')
        row_y += max(54, len(text) * 42 + 12)
    if section['notes']:
        draw.line((77, row_y + 6, 822, row_y + 6), fill='#D8DED6', width=2)
        row_y += 24
        for text in section['notes']:
            for part in text:
                draw.text((79, row_y), part, font=note_font, fill='#445C54')
                row_y += 36
            row_y += 8
    assert row_y <= bottom - 15, section['name']
    y = bottom + 28

output = root / 'images/help-card.png'
temporary = output.with_suffix('.tmp.png')
canvas.save(temporary, optimize=True)
temporary.replace(output)
print(f'{len(sections)} sections, {width}x{height}')
