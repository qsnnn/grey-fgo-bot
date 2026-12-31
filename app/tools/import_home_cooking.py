"""Extend the catalog with photographed Chinese everyday cooking from CookLikeHOC."""
import concurrent.futures
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import unquote, urljoin

from expand_food_catalog import CACHE, DEST, ROOT, fetch, photo

BASE = 'https://raw.githubusercontent.com/Gar-b-age/CookLikeHOC/main/'


def document(path):
    cache = CACHE / ('hoc-' + hashlib.sha256(path.encode()).hexdigest() + '.md')
    if not cache.is_file():
        cache.write_bytes(fetch(BASE + path))
    return cache.read_text(encoding='utf-8-sig')


def import_recipe(path):
    content = document(path)
    name = Path(path).stem
    image = re.search(r'!\[[^\]]*\]\((.+)\)', content.split('## ', 1)[0])
    ingredients = re.search(r'## 配料\s*\n(.*?)(?=\n## |\Z)', content, re.S)
    steps = re.search(r'## 步骤\s*\n(.*?)(?=\n## |\Z)', content, re.S)
    if not image or not ingredients or not steps:
        return None
    image_path = unquote(image[1].split(' "', 1)[0])
    image_url = BASE.rstrip('/') + image_path if image_path.startswith('/') else urljoin(BASE + path, image_path)
    ingredients_text = ingredients[1]
    references = []
    for label, linked in re.findall(r'\[([^\]]+)\]\(([^)]+\.md)\)', ingredients_text):
        linked = unquote(linked).lstrip('/')
        if linked.startswith('配料/'):
            references.append(label + '：\n' + document(linked))
    clean = lambda text: re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text)
    ingredient_lines = [re.sub(r'^[-*]\s*', '', clean(line.strip()))
                        for line in ingredients_text.splitlines() if line.strip()]
    if not ingredient_lines:
        return None
    dish_id = str(900000000000000 + int(hashlib.sha256(path.encode()).hexdigest()[:11], 16))
    photo(dish_id, image_url)
    return dict(id=dish_id, name=name, area='Chinese', category=path.split('/')[0],
                home_style=True, ingredients=ingredient_lines,
                instructions=clean(steps[1]) + ('\n调味料配方参考：\n' + '\n'.join(references) if references else ''),
                source='https://github.com/Gar-b-age/CookLikeHOC/blob/main/' + path)


def canonical(name):
    return re.sub(r'[\s（）()··-]|版本', '', name).replace('西红柿', '番茄').replace('宫保', '宫爆')


def main():
    catalog = json.loads((DEST / 'catalog.json').read_text(encoding='utf-8'))
    names = {canonical(row['name']) for row in catalog if row['area'] == 'Chinese'}
    tree = json.loads((ROOT / 'data/server-deploy/CookLikeHOC-tree.json').read_text(encoding='utf-8'))
    paths = [row['path'] for row in tree['tree'] if row['path'].endswith('.md')
             and row['path'].count('/') == 1 and not row['path'].endswith('README.md')
             and row['path'].split('/')[0] not in {'docs', '配料', '饮品'}
             and canonical(Path(row['path']).stem) not in names]
    added = []
    failures = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        jobs = {pool.submit(import_recipe, path): path for path in paths}
        for index, job in enumerate(concurrent.futures.as_completed(jobs), 1):
            try:
                row = job.result()
                if row and canonical(row['name']) not in names:
                    added.append(row)
                    names.add(canonical(row['name']))
            except Exception as error:
                failures.append({'path': jobs[job], 'error': str(error)[:200]})
            if index % 40 == 0:
                print('Processed', index, '/', len(jobs), 'added', len(added), flush=True)
    result = catalog + added
    temporary = DEST / 'catalog.tmp'
    temporary.write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
    temporary.replace(DEST / 'catalog.json')
    (CACHE / 'hoc-added.json').write_text(json.dumps(added, ensure_ascii=False), encoding='utf-8')
    (CACHE / 'hoc-failures.json').write_text(json.dumps(failures, ensure_ascii=False), encoding='utf-8')
    (DEST / 'CookLikeHOC-SOURCE.txt').write_text(
        'Recipes and dish photographs: https://github.com/Gar-b-age/CookLikeHOC\n'
        'Recipe information organized from the publicly released Home Original Chicken ingredient traceability report.\n'
        'This is a community project, not the official restaurant repository. Each recipe retains its source URL.\n',
        encoding='utf-8')
    print('Added', len(added), 'Chinese total', sum(r['area'] == 'Chinese' for r in result),
          'catalog', len(result), 'failures', len(failures), flush=True)


if __name__ == '__main__':
    main()
