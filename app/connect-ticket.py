import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import secrets
import time
from astrbot_plugin_food_fgo.public_url import public_https_url
from astrbot_plugin_food_fgo.account_book import AccountBook

spec = importlib.util.spec_from_file_location('connect_common', Path(__file__).with_name('connect-common.py'))
common = importlib.util.module_from_spec(spec)
spec.loader.exec_module(common)


def issue(member):
    settings = common.config()
    if not public_https_url(settings.get('public_origin', settings.get('origin'))):
        return {'message': '服务器绑定网站等待域名和HTTPS配置，暂时不能生成公网绑定链接。已有绑定仍保留；若官方要求二次验证，也需等待验证网站启用。'}
    code = secrets.token_hex(16)
    digest = hashlib.sha256(code.encode()).hexdigest()
    confirmation = secrets.token_hex(6).upper()
    expires = int(time.time()) + 900
    ticket = {'member': member, 'hash': digest, 'expires': expires, 'confirmation': confirmation}
    common.write_secret(common.DATA / 'tickets' / (digest + '.bin'), ticket)
    common.write_secret(common.DATA / 'confirmations' / (confirmation + '.bin'), ticket)
    common.relay(settings, 'ticket', {'hash': digest, 'expires': expires, 'confirmation': confirmation})
    return {'url': settings.get('public_origin',settings['origin']) + '/connect#' + code,
            'message': '请打开专属链接，在网页确认 QQ 归属后选择区服、绑定游戏账号。链接15分钟有效。'}


def confirm(member, value):
    value = value.upper()
    if len(value) != 12 or any(c not in '0123456789ABCDEF' for c in value):
        return {'message': '确认码格式不正确。'}
    path = common.DATA / 'confirmations' / (value + '.bin')
    if not path.is_file():
        return {'message': '确认码不存在或已使用，请重新获取绑定链接。'}
    ticket = common.read_secret(path)
    if ticket['member'] != member or ticket['expires'] < time.time():
        return {'message': '请使用发起绑定的同一个 QQ 确认，过期后需重新获取链接。'}
    accounts=AccountBook(common.DATA.parent).public(member)
    common.relay(common.config(), 'confirm', {'hash': ticket['hash'],'accounts':accounts})
    path.unlink()
    return {'message': 'QQ 归属确认成功，请回到绑定网页选择区服并登录游戏账号。'}


def friend_entry():
    settings=common.config();origin=settings.get('public_origin',settings.get('origin',''))
    if not public_https_url(origin):return {'message':'好友档案网站暂时不可用。'}
    return {'url':origin+'/friends','message':'请打开好友档案页，输入 QQ 后复制页面生成的「好友导出 确认码」，在群内 @我发送一次，网页会直接显示该 QQ 的绑定账号，无需第二次确认。'}


def friend_confirm(member,confirmation):
    from astrbot_plugin_food_fgo.process_lock import operation_lock
    confirmation=confirmation.upper()
    if len(confirmation)!=12 or any(c not in '0123456789ABCDEF' for c in confirmation):return {'message':'登录确认码格式不正确。'}
    settings=common.config()
    try:
        found=common.relay(settings,'friends-lookup',{'confirmation':confirmation})
        digest=found['hash'];path=common.DATA/'tickets'/(digest+'.bin')
        with operation_lock(common.DATA/'tickets'/(digest+'.claim.lock')):
            # Resolve again under the shared lock: a group message can claim once.
            found=common.relay(settings,'friends-lookup',{'confirmation':confirmation})
            accounts=AccountBook(common.DATA.parent).public(member)
            common.write_secret(path,{'member':member,'hash':digest,'expires':found['expires'],'confirmation':confirmation})
            common.relay(settings,'confirm',{'hash':digest,'accounts':accounts})
        return {'message':'QQ 登录确认成功，请回到原网页选择已绑定账号导出，无需再发确认指令。' if accounts else 'QQ 登录确认成功，但这个 QQ 尚未绑定游戏账号，请先发送「绑定账号」。'}
    except Exception:
        return {'message':'登录指令已过期、已使用或暂时不可用，请刷新好友档案页重新获取指令。'}


def strength_confirm(member,confirmation):
    return _confirm_read(member, confirmation, 'strength')


def roll_confirm(member,confirmation):
    return _confirm_read(member, confirmation, 'roll')


def _confirm_read(member, confirmation, scope):
    """A number is never an account selector. Authorize only the QQ sender."""
    import sqlite3
    from astrbot_plugin_food_fgo.process_lock import operation_lock
    label, lookup = {'strength': ('强度分析', 'strength-lookup'),
                     'roll': ('报菜名', 'roll-lookup')}[scope]
    confirmation=confirmation.upper()
    if len(confirmation)!=12 or any(c not in '0123456789ABCDEF' for c in confirmation):
        return {'message':f'请在{label}页重新生成指令。'}
    try:
        settings=common.config()
        query={'confirmation':confirmation}
        digest=common.relay(settings,lookup,query)['hash']
        if len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest):
            raise ValueError('Invalid ticket')
        with operation_lock(common.DATA/'tickets'/(digest+'.claim.lock')):
            found=common.relay(settings,lookup,query)
            if digest!=found['hash'] or found['expires']<=time.time() or found.get('scope')!=scope:
                raise ValueError('Expired')
            qq=found['qq']
            dbfile=common.DATA.parent/'admin'/'friend-reminders.sqlite'
            matched=False
            if dbfile.exists():
                conn=sqlite3.connect(dbfile.resolve().as_uri()+'?mode=ro',uri=True)
                try:
                    links=conn.execute('SELECT qq,owner FROM qq_identities WHERE qq=? OR owner=?',(qq,member)).fetchall()
                finally:
                    conn.close()
                if links and links!=[(qq,member)]:
                    return {'message':f'无法确认本次请求，请检查本人 QQ 号并在{label}页重新生成指令。'}
                matched=bool(links)
            # The official bot supplies the sender identity. An unregistered number
            # grants no rights and is never saved or used as an account owner.
            if not isinstance(member,str) or not member.strip():
                raise ValueError('Missing QQ sender')
            accounts=[{k:x.get(k) for k in ('id','label','server','default')} for x in AccountBook(common.DATA.parent).public(member)]
            if scope!='roll' or accounts:
                common.write_secret(common.DATA/'tickets'/(digest+'.bin'),{'member':member,'hash':digest,'expires':found['expires'],'scope':scope})
            payload={'hash':digest,'scope':scope,'accounts':accounts,'numberMatched':matched}
            if scope=='roll' and not matched:
                payload.update(senderVerified=True,senderConfirmation=confirmation)
            common.relay(settings,'confirm',payload)
            if scope=='roll' and not accounts:
                return {'message':'报菜名已确认发令身份，尚未绑定游戏账号。国服可回网页用哔哩哔哩扫码上场，也可先发送「绑定账号」。'}
        return {'message':f'{label}验证完成，请回到你生成指令的网页。'}
    except Exception:
        return {'message':f'{label}指令已失效、已使用或暂时不可用，请重新生成。'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--member', required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--confirm')
    mode.add_argument('--friends',action='store_true')
    mode.add_argument('--friend-confirm')
    mode.add_argument('--strength-confirm')
    mode.add_argument('--roll-confirm')
    arguments = parser.parse_args()
    try:
        if arguments.roll_confirm is not None:
            result = roll_confirm(arguments.member, arguments.roll_confirm)
        elif arguments.strength_confirm is not None:
            result = strength_confirm(arguments.member, arguments.strength_confirm)
        elif arguments.friend_confirm is not None:
            result = friend_confirm(arguments.member, arguments.friend_confirm)
        elif arguments.friends:
            result = friend_entry()
        elif arguments.confirm is not None:
            result = confirm(arguments.member, arguments.confirm)
        else:
            result = issue(arguments.member)
    except Exception:
        result = {'message': '报菜名暂时连接失败，请稍后重试。' if arguments.roll_confirm is not None else
                  '绑定网站暂时连接失败，请稍后重试。'}
    print(json.dumps(result, ensure_ascii=False), flush=True)
