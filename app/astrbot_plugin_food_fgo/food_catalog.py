import json
import re
from random import SystemRandom
from pathlib import Path


class FoodCatalog:
    def __init__(self, project: Path):
        self.root = project / 'data' / 'food-catalog'
        entries = json.loads((self.root / 'catalog.json').read_text(encoding='utf-8'))
        self.dishes = {dish['id']: dish for dish in entries
                       if (self.root / (dish['id'] + '.jpg')).is_file()}
        self.recent = {}
        self.history_file = self.root / 'recommendation-history.json'
        self.global_recent = []
        if self.history_file.is_file():
            history = json.loads(self.history_file.read_text(encoding='utf-8'))
            self.recent = {k: [i for i in v if i in self.dishes][-10:]
                           for k, v in history.get('members', {}).items()}
            self.global_recent = [i for i in history.get('global', []) if i in self.dishes][-10:]

    @staticmethod
    def session_key(key):
        return json.dumps(key, ensure_ascii=False)

    @staticmethod
    def cuisine_preference(context):
        """Latest explicit cuisine request wins; everyday meals default to Chinese."""
        cuisines = {
            'Chinese': ['中餐', '中式', '中国菜', '家常', '川菜', '粤菜', '湘菜', '鲁菜',
                        '徽菜', '苏菜', '浙菜', '闽菜', '东北菜', '本帮菜', '淮扬菜'],
            'Japanese': ['日式', '日料', '日本菜'],
            'Korean': ['韩式', '韩餐', '韩料', '韩国菜'],
            'Italian': ['意大利', '意式', '披萨', 'pizza'],
            'French': ['法式', '法餐', '法国菜'],
            'Thai': ['泰式', '泰餐', '泰国菜'],
            'Indian': ['印度菜', '印式'],
            'Mexican': ['墨西哥'],
            'American': ['美式', '美国菜', '汉堡'],
            'British': ['英式', '英国菜'],
            'international': ['西餐', '外国菜', '异国菜', '其他国家的菜'],
        }
        preference = 'Chinese'
        latest = -1
        lowered = context.lower()
        for cuisine, words in cuisines.items():
            for word in words:
                for match in re.finditer(re.escape(word), lowered):
                    before = lowered[max(0, match.start() - 12):match.start()]
                    before = re.split(r'但|不过|可是|然而', before)[-1]
                    if re.search(r'(?:不想|不要|不吃|不来|别|拒绝|讨厌|不喜欢)[^，。！？\n]{0,10}$', before):
                        if match.start() > latest:
                            latest = match.start()
                            preference = 'international' if cuisine == 'Chinese' else 'Chinese'
                        continue
                    if match.start() > latest:
                        latest, preference = match.start(), cuisine
        return preference

    def candidates(self, excluded, context):
        """Rotate through the entire library without a huge model prompt."""
        available = [dish for dish in self.dishes.values() if dish['id'] not in excluded]
        cuisine = self.cuisine_preference(context)
        preferred = [dish for dish in available if
                     (dish['area'] != 'Chinese' if cuisine == 'international' else dish['area'] == cuisine)]
        if preferred:
            available = preferred
        elif cuisine == 'Chinese':
            return []
        random = SystemRandom()
        random.shuffle(available)
        if len(available) <= 160:
            return available
        terms = set(re.findall(r'[a-z]{3,}|[\u4e00-\u9fff]{2}', context.lower()))
        # Include overlapping Chinese pairs so a preference embedded in a sentence matches.
        for phrase in re.findall(r'[\u4e00-\u9fff]+', context):
            terms.update(phrase[i:i + 2] for i in range(len(phrase) - 1))
        aliases = {'鸡肉': ['chicken', '鸡'], '牛肉': ['beef', '牛'],
                   '猪肉': ['pork', '猪'], '素食': ['vegetarian', 'vegan', '素菜'],
                   '海鲜': ['seafood', '水产'], '意大利': ['italian'],
                   '日本': ['japanese'], '泰国': ['thai'], '中餐': ['chinese']}
        for term, alternatives in aliases.items():
            if term in context:
                terms.update(alternatives)

        def relevance(dish):
            text = ' '.join([dish['name'], dish['area'], dish['category'],
                             *dish['ingredients']]).lower()
            return sum(term in text for term in terms)

        ranked = sorted(available, key=relevance, reverse=True)
        selected = [dish for dish in ranked[:80] if relevance(dish) > 0]
        selected_ids = {dish['id'] for dish in selected}
        # Rank preferences within the requested cuisine, then rotate the rest.
        chinese = [dish for dish in available if dish['area'] == 'Chinese'
                   and dish['id'] not in selected_ids]
        selected.extend(chinese[:max(0, 120 - len(selected))])
        selected_ids = {dish['id'] for dish in selected}
        selected.extend(dish for dish in available if dish['id'] not in selected_ids)
        selected = selected[:160]
        random.shuffle(selected)
        return selected

    def prompt(self, key, content, context=''):
        key = self.session_key(key)
        recent = self.recent.get(key, [])
        recommendation = (content in {'吃什么', '今天吃什么', '换一个', '换一道', '再推荐一个'}
                          or bool(re.search(r'吃什么|推荐.*(?:菜|吃|餐)|(?:想吃|来一道|换一道)', content)))
        recipe = '怎么做' in content or content.startswith('做法 ')
        if recipe and recent:
            dish = self.dishes[recent[-1]]
            return ('用户正在追问刚才推荐菜的做法。刚才推荐的是 ' + dish['name']
                    + '。根据对话中的实际菜名、份量和偏好回答；未指定人数时按1至2人份。'
                    '批量配方请换算为家庭份量，商用调料根据附带配方说明家庭替代做法。参考食材：'
                    + json.dumps(dish['ingredients'], ensure_ascii=False)
                    + '\n参考步骤：' + dish['instructions']), False
        if not recommendation:
            return '', False
        excluded = set(recent[-10:] + self.global_recent[-10:])
        options = [{k: dish[k] for k in ('id', 'name', 'area', 'category', 'ingredients')}
                   for dish in self.candidates(excluded, context + '\n' + content)]
        return (
            '用户要直接获得一道配图菜品推荐。你负责根据对话中的饮食偏好、忌口、预算、'
            '用餐时间和已推荐菜品选择合适菜品。请从以下有真实菜图的菜品中选一道，'
            '用自然中文菜名推荐，简短说明理由，无需先追问菜系。'
            '日常默认推荐中餐、家常菜；仅用户明确要求其他菜系时推荐对应菜系。'
            '列表已随机排序且排除了近期推荐，请只从列表中选择，避免固定以同一道菜起手。'
            '首行必须写 [菜号:编号]，程序会移除该行并附上对应菜图。'
            '其余内容正常用中文回复，不输出图片链接。'
            '如果没有符合明确忌口的菜品，直接说明并请用户补充，勿强行推荐。'
            '\n可选菜品：' + json.dumps(options, ensure_ascii=False)
        ), True

    def accept(self, key, text):
        key = self.session_key(key)
        match = re.match(r'^\s*\[菜号[:：]\s*(\d+)\s*\]\s*', text)
        if match is None or match[1] not in self.dishes:
            return text, None
        dish_id = match[1]
        if len(self.recent) >= 1000 and key not in self.recent:
            self.recent.pop(next(iter(self.recent)))
        self.recent[key] = (self.recent.get(key, []) + [dish_id])[-10:]
        self.global_recent = (self.global_recent + [dish_id])[-10:]
        temporary = self.history_file.with_suffix('.tmp')
        temporary.write_text(json.dumps({'members': self.recent, 'global': self.global_recent},
                                        ensure_ascii=False), encoding='utf-8')
        temporary.replace(self.history_file)
        return text[match.end():], str(self.root / (dish_id + '.jpg'))
