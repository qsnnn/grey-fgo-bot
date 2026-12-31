"""Project a verified game export to the private warehouse fields used by GreyRoll."""
import base64
import gzip
import hashlib
import hmac
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def roll_bond_ids(root):
    # The public reference file may be absent on an older deployment.
    try:
        mapping = json.loads((root/'greyroll'/'bonds.json').read_bytes())
    except FileNotFoundError:
        return {}
    return {sid: tuple(ce['id'] for ce in entries) for sid, entries in mapping.items()}


def pack_roster(cache, *, server, member, token, root, bond_ids):
    """Read all owned playable cards. Never send instance IDs or raw tables."""
    base, changes = cache['replaced'], cache.get('updated') or {}
    if not isinstance(base['userSvt'], list) or len(base['userGame']) != 1:
        raise ValueError('Missing roster')
    master = base['userGame'][0]
    # The bot can refresh the catalogue while this agent is running.
    playable = json.loads((root/'astrbot_plugin_food_fgo'/'bond-master.json').read_bytes())['servants']

    def rows(name):
        return [*base.get(name, []), *changes.get(name, [])]

    def table(name, key):
        merged = {}
        for row in rows(name):
            merged.setdefault(str(row[key]), {}).update(row)
        return merged

    def level(n):
        if type(n) is int or isinstance(n, str) and len(n) <= 4 and n.isdecimal():
            if 0 <= int(n) < 1000:
                return int(n)
        return '?'

    def rank(card):
        return card['grand'], *(v if v != '?' else 0 for v in (card['np'], card['lv']))

    # The same class can have a replacement crown or a removal in updated.
    grands = {str(r.get('grandGraphId', 'card-' + str(r['userSvtId']))): str(r['userSvtId'])
              for r in rows('userSvtGrand')}
    crowned = {ref for ref in grands.values() if ref.isdecimal() and int(ref) > 0}
    bonds = table('userSvtCollection', 'svtId')
    appends = table('userSvtAppendPassiveSkillLv', 'userSvtId')
    unlocks = table('userSvtAppendPassiveSkill', 'svtId')
    append_known = all(isinstance(base.get(t), list) for t in
                       ('userSvtAppendPassiveSkill', 'userSvtAppendPassiveSkillLv'))
    owned = table('userSvtStorage', 'id')
    owned.update(table('userSvt', 'id'))
    # A rank or collection record is not evidence that a CE is still held.
    held = {str(row['svtId']) for row in owned.values()}
    storage_known = isinstance(base.get('userSvtStorage'), list)
    units = {}
    for ref, row in owned.items():
        sid = str(row['svtId'])
        if sid not in playable:
            continue
        extra = appends.get(ref, {})
        nums = extra.get('appendPassiveSkillNums', [])
        values = extra.get('appendPassiveSkillLvs', [])
        levels = dict(zip(map(str, nums), values))
        unlocked = set(map(str, unlocks.get(sid, {}).get('unlockNums', [])))
        complete = append_known and len(nums) == len(values)
        unit = dict(grand=ref in crowned, np=level(row.get('treasureDeviceLv1')),
                    lv=level(row.get('lv')), bond=level(bonds.get(sid, {}).get('friendshipRank')),
                    sk=[level(row.get('skillLv'+str(i))) for i in range(1, 4)],
                    ap=[level(levels[k]) if k in levels else '?' if not complete else 1 if k in unlocked else '–'
                        for k in map(str, range(100, 105))])
        if bond_ids.get(sid):
            found = [ce for ce in bond_ids[sid] if str(ce) in held]
            if found or storage_known:
                unit['bondCes'] = found
        if sid not in units or rank(unit) > rank(units[sid]):
            units[sid] = unit
    if not units:
        raise ValueError('No recognized playable servants')
    player = dict(name=str(master.get('name') or '御主')[:24], lv=level(master.get('lv')), units=units)
    if not member or not token:
        raise ValueError('Missing identity')
    principal = hmac.new(token.encode(), ('greyRoll:v1:' + member).encode(), hashlib.sha256).hexdigest()
    raw = json.dumps(dict(greyRoll=1, players=[player], principal=principal, server=server),
                     ensure_ascii=False, separators=(',', ':')).encode()
    return base64.b64encode(gzip.compress(raw, compresslevel=5)).decode(), player['name'], player['lv']


def scan_snapshot(raw: bytes, server: str, secret: str):
    """Only the approved game session supplies the user ID. Keep it out of the room."""
    if server not in ('ios', 'android'):
        raise ValueError('Unsupported region')
    cache = json.loads(raw)['cache']
    uid = str(cache['replaced']['userGame'][0].get('userId', ''))
    if not uid.isascii() or not uid.isdigit() or not 1 <= len(uid) <= 24 or not int(uid):
        raise ValueError('Missing game profile')
    return pack_roster(cache, server=server, member=f'scan:{server}:{int(uid)}', token=secret,
                       root=ROOT, bond_ids=roll_bond_ids(ROOT))
