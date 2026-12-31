import re

PROFILE_SELECTOR=r'(?:国服|日服)[1-9][0-9]*'

def split_profile_command(text):
    words=text.split();selectors=[w for w in words if re.fullmatch(PROFILE_SELECTOR,w)]
    if len(selectors)>1:raise ValueError('一次只能指定一个账号')
    return ' '.join(w for w in words if w not in selectors),selectors[0] if selectors else None
