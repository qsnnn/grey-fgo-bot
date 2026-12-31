"""Import photographed recipes; safe to rerun after interrupted downloads."""
import concurrent.futures
import hashlib
import io
import json
import re
import string
import time
from pathlib import Path
from urllib.parse import unquote, urljoin

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / 'data/food-catalog'
CACHE = ROOT / 'data/food-import-cache'
CACHE.mkdir(exist_ok=True)


def fetch(url):
    for attempt in range(4):
        try:
            response = requests.get(url, timeout=(15, 60))
            response.raise_for_status()
            return response.content
        except requests.RequestException:
            if attempt == 3:
                raise
            time.sleep(attempt + 1)


def photo(dish_id, url):
    path = DEST / (dish_id + '.jpg')
    if not path.exists():
        image = Image.open(io.BytesIO(fetch(url))).convert('RGB')
        if min(image.size) < 120:
            raise ValueError('Image too small')
        image.thumbnail((1000, 1000))
        temporary = path.with_suffix('.tmp')
        image.save(temporary, format='JPEG', quality=88)
        temporary.replace(path)


def meals(letter):
    cache = CACHE / ('mealdb-' + letter + '.json')
    if not cache.exists():
        data = fetch('https://www.themealdb.com/api/json/v1/1/search.php?f=' + letter)
        json.loads(data)
        cache.write_bytes(data)
    return json.loads(cache.read_bytes()).get('meals') or []


def import_meal(row):
    dish_id = row['idMeal']
    photo(dish_id, row['strMealThumb'])
    return dict(id=dish_id, name=row['strMeal'], area=row.get('strArea') or '',
                category=row.get('strCategory') or '',
                ingredients=[((row.get('strMeasure'+str(i)) or '').strip() + ' ' +
                              row['strIngredient'+str(i)].strip()).strip()
                             for i in range(1, 21) if (row.get('strIngredient'+str(i)) or '').strip()],
                instructions=row['strInstructions'],
                source='https://www.themealdb.com/meal/' + dish_id)


def import_chinese(path):
    cached = CACHE / (hashlib.sha256(path.encode()).hexdigest() + '.md')
    raw_url = 'https://raw.githubusercontent.com/Anduin2017/HowToCook/master/' + path
    if not cached.exists():
        cached.write_bytes(fetch(raw_url))
    content = cached.read_text(encoding='utf-8').lstrip('\ufeff\n ')
    # Preview before the ingredient list, never an unrelated step or illustration.
    introduction = content.split('## ', 1)[0]
    match = re.search(r'!\[[^\]]*\]\((.+)\)', introduction)
    if not match:
        return None
    image_url = urljoin(raw_url, unquote(match[1].split(' "', 1)[0]))
    heading = re.search(r'^#\s+(.+)', content, re.M)
    if not heading:
        return None
    name = heading[1].removesuffix('的做法').strip()
    ingredients = re.search(r'## 必备原料和工具\s*\n(.*?)(?=\n## |\Z)', content, re.S)
    operations = re.search(r'## 操作\s*\n(.*?)(?=\n## |\Z)', content, re.S)
    if not ingredients or not operations:
        return None
    dish_id = str(800000000000000 + int(hashlib.sha256(path.encode()).hexdigest()[:11], 16))
    photo(dish_id, image_url)
    categories = {'meat_dish': '荤菜', 'vegetable_dish': '素菜', 'staple': '主食',
                  'aquatic': '水产', 'breakfast': '早餐', 'soup': '汤羹', 'dessert': '甜点'}
    ingredient_lines = [re.sub(r'^[-*]\s*', '', line.strip()).strip() for line in
                        ingredients[1].splitlines() if line.strip()]
    return dict(id=dish_id, name=name, area='Chinese',
                category=categories[path.split('/')[1]],
                ingredients=ingredient_lines,
                instructions=re.sub(r'!\[[^\]]*\]\([^)]+\)', '', content),
                source='https://github.com/Anduin2017/HowToCook/blob/master/' + path)


def collect(function, inputs, catalog):
    failures = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        jobs = {pool.submit(function, item): item for item in inputs}
        for count, future in enumerate(concurrent.futures.as_completed(jobs), 1):
            try:
                row = future.result()
                if row:
                    catalog[row['id']] = row
            except Exception as error:
                failures.append({'item': str(jobs[future])[:160], 'error': str(error)[:200]})
            if count % 50 == 0:
                print(function.__name__, count, '/', len(jobs), 'catalog', len(catalog), flush=True)
    return failures


def main():
    catalog = {row['id']: row for row in json.loads((DEST / 'catalog.json').read_text(encoding='utf-8'))}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        all_meals = [row for batch in pool.map(meals, string.ascii_lowercase) for row in batch]
    print('MealDB recipes found:', len(all_meals), flush=True)
    failures = collect(import_meal, all_meals, catalog)
    tree = json.loads((ROOT / 'data/server-deploy/HowToCook-tree.json').read_text(encoding='utf-8'))
    paths = [x['path'] for x in tree['tree'] if x['path'].endswith('.md')
             and x['path'].startswith('dishes/') and x['path'].split('/')[1] in
             {'meat_dish', 'vegetable_dish', 'staple', 'aquatic', 'breakfast', 'soup', 'dessert'}]
    failures += collect(import_chinese, paths, catalog)
    temporary = DEST / 'catalog.tmp'
    temporary.write_text(json.dumps(list(catalog.values()), ensure_ascii=False), encoding='utf-8')
    temporary.replace(DEST / 'catalog.json')
    (CACHE / 'failures.json').write_text(json.dumps(failures, ensure_ascii=False), encoding='utf-8')
    (DEST / 'HowToCook-LICENSE.txt').write_bytes(fetch('https://raw.githubusercontent.com/Anduin2017/HowToCook/master/LICENSE'))
    print('TOTAL', len(catalog), 'CHINESE', sum(x['area'] == 'Chinese' for x in catalog.values()),
          'FAILURES', len(failures), flush=True)


if __name__ == '__main__':
    main()
