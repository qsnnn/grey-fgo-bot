"""Read-only friend report and Excel serialization; no authentication endpoints."""
import io,zipfile,re
from datetime import datetime,timezone,timedelta
from xml.sax.saxutils import escape

COLUMNS=['昵称','UID','等级','关系状态','原始昵称','关系创建时间','更新时间','最后登录时间','多久前登录']

def login_error_message(state):
    from astrbot_plugin_food_fgo.login_errors import login_failure
    return login_failure(state)['message']


def display_name(raw):
    return re.sub(r'\[(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|-|/?(?:b|i|u|s|sub|sup))\]','',raw).strip()

def relationship_time(value):
    try:
        seconds=int(value)
        if seconds<=0:return '未提供'
        return datetime.fromtimestamp(seconds,timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S')
    except (ValueError,TypeError,OverflowError,OSError):return '未提供'


def last_login_cells(player,server_time):
    # Client: FriendOperationItemListViewItem.LoginTime ->
    # OtherUserGameEntity.getUpdatedAt -> userSvtLeaderHash[0].updatedAt.
    # Never substitute relation timestamps, equipment timestamps, max(), or
    # another support deck if the client-designated field is unavailable.
    leaders=player.get('userSvtLeaderHash')
    if not isinstance(leaders,list) or not leaders or not isinstance(leaders[0],dict):return ['未提供','未提供']
    try:
        stamp=int(leaders[0].get('updatedAt'));now=int(server_time)
        if stamp<=0 or stamp>now+120:return ['未提供','未提供']
    except (ValueError,TypeError,OverflowError):return ['未提供','未提供']
    absolute=relationship_time(stamp)
    if absolute=='未提供':return [absolute,absolute]
    delta=max(0,now-stamp)
    if delta<60:relative='刚刚（不足1分钟）'
    elif delta<3600:relative=str(delta//60)+'分钟前'
    elif delta<86400:
        hours,minutes=divmod(delta//60,60);relative=str(hours)+'小时'+(str(minutes)+'分钟' if minutes else '')+'前'
    else:
        days,hours=divmod(delta//3600,24);relative=str(days)+'天'+(str(hours)+'小时' if hours else '')+'前'
    return [absolute,relative]



# Friend snapshots include every support lineup. Keep their larger budget local
# to this read-only endpoint; SDK/password requests retain their original limits.
FRIEND_WIRE_LIMIT=32*1024*1024
FRIEND_DECODE_LIMIT=48*1024*1024
FRIEND_NODE_LIMIT=2_000_000

def decode_friend_response(raw):
    import base64,gzip,zlib,urllib.parse,json
    def pairs(items):
        out={}
        for k,v in items:
            if k in out:raise ValueError('好友响应包含重复字段，已停止读取。')
            out[k]=v
        return out
    for _ in range(5):
        if len(raw)>FRIEND_DECODE_LIMIT:raise ValueError('好友数据读取失败：响应超过安全容量上限，请联系管理员；无需重新填写密码。')
        raw=raw.strip()
        try:
            if raw.startswith((b'{',b'\xef\xbb\xbf{')):
                root=json.loads(raw.decode('utf-8-sig'),object_pairs_hook=pairs)
                stack=[(root,0)];nodes=0
                while stack:
                    value,depth=stack.pop();nodes+=1
                    if depth>32 or nodes>FRIEND_NODE_LIMIT:raise ValueError('好友数据读取失败：数据结构超过安全容量上限，请联系管理员。')
                    if isinstance(value,dict):stack.extend((v,depth+1) for v in value.values())
                    elif isinstance(value,list):stack.extend((v,depth+1) for v in value)
                if not isinstance(root,dict):raise ValueError('好友响应格式无效。')
                return root
            if raw.startswith(b'\x1f\x8b'):
                with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:raw=stream.read(FRIEND_DECODE_LIMIT+1)
            elif raw.startswith((b'x\x01',b'x\x9c',b'x\xda')):
                stream=zlib.decompressobj();raw=stream.decompress(raw,FRIEND_DECODE_LIMIT+1)
                if not stream.eof:raise ValueError('好友数据读取失败：压缩响应超过安全容量上限。')
            elif b'%' in raw:raw=urllib.parse.unquote_to_bytes(raw)
            else:raw=base64.b64decode(raw,validate=True)
        except (UnicodeError,OSError,zlib.error,RecursionError) as error:
            raise ValueError('好友数据读取失败：响应无法解析，请稍后重试。') from None
    raise ValueError('好友数据读取失败：响应编码无效，请稍后重试。')

def fetch_friend_response(client,params):
    import urllib.request,urllib.parse,urllib.error,ssl
    from fgo_local_exporter.protocol import SERVERS
    if client.game_url!=SERVERS[client.server][1]:raise ValueError('好友接口地址不匹配，已停止读取。')
    fields=dict(params,key='friendtop')
    url=client.game_url+'/rongame_beta/rgfate/60_1001/ac.php?'+urllib.parse.urlencode({'_userId':fields['userId'],'_key':'friendtop'})
    req=urllib.request.Request(url,urllib.parse.urlencode(fields).encode(),headers={'User-Agent':'Dalvik/2.1.0 (Linux; U; Android 9)','Content-Type':'application/x-www-form-urlencoded','X-Unity-Version':'2019.4.40f1'})
    try:
        with client._opener.open(req,timeout=30) as response:raw=response.read(FRIEND_WIRE_LIMIT+1)
        if len(raw)>FRIEND_WIRE_LIMIT:raise ValueError('好友数据读取失败：响应超过安全容量上限，请联系管理员；无需重新填写密码。')
        return decode_friend_response(raw)
    except urllib.error.URLError:
        raise ValueError('好友数据读取失败：连接官方服务失败或超时，请稍后重试。') from None
    finally:fields.clear()


def friend_report(root, uid):
    response = root['response'][0]
    if str(response.get('resCode')) not in ('0', '00') or response.get('fail') or response.get('nid') != 'friend_top':
        raise ValueError('好友接口未返回有效数据，请重新登录。')
    cache = root['cache']
    relations = cache.get('replaced', {}).get('tblFriend')
    players = cache.get('updated', {}).get('otherUserGame', cache.get('replaced', {}).get('otherUserGame', []))
    if relations is None:
        raise ValueError('好友关系表缺失，无法判断完整性。')
    index = {str(row['userId']): row for row in players}
    rows = []
    for rel in relations:
        left, right = str(rel['userId']), str(rel['friendId'])
        if uid not in (left, right):
            raise ValueError('好友关系不属于当前角色。')
        other_id = right if left == uid else left
        player = index.get(other_id)
        if not player or not str(player.get('friendCode', '')).isdigit() or not player.get('userName'):
            raise ValueError('玩家昵称或好友码不完整，本次不生成不完整名单。')
        raw=str(player['userName'])
        rows.append([display_name(raw),str(player['friendCode']),str(player.get('userLv','')),str(rel['status']),raw,relationship_time(rel.get('createdAt')),relationship_time(rel.get('updatedAt'))]+last_login_cells(player,cache['serverTime']))
    if len({row[1] for row in rows}) != len(rows) or len(index) != len(rows):
        raise ValueError('关系与玩家资料数量不一致，请重试。')
    return {'uid': uid, 'capture_time': datetime.fromtimestamp(int(cache['serverTime']), timezone(timedelta(hours=8))).isoformat(),
            'friends': [r for r in rows if r[3] == '3'], 'other': [r for r in rows if r[3] != '3'],
            'total': len(rows), 'complete': True}

def workbook(report):
    """Generate Excel OOXML at runtime; every user value is an inert text cell."""
    sheets = [('好友名单', [COLUMNS] + report['friends']),
              ('其他关系', [COLUMNS] + report['other']),
              ('导出核对', [['项目', '结果'], ['当前角色UID', report['uid']], ['取数时间', report['capture_time']],
                        ['好友数（状态3）', str(len(report['friends']))], ['其他关系数', str(len(report['other']))],
                        ['接口关系总数', str(report['total'])], ['缺失或重复', '0'],
                        ['完整性范围', '接口全量关系与玩家资料一一匹配；未独立核对游戏页面人数'],
                        ['其他关系说明', '状态3为好友，状态1、2单独列出'],
                        ['昵称说明','昵称移除游戏颜色与格式标签；原始昵称保留接口原文'],
                        ['时间说明','北京时间 UTC+8；关系创建时间不等同于已确认的通过好友时间'],
                        ['最后登录口径','与客户端好友列表一致：userSvtLeaderHash[0].updatedAt；不表示实时在线状态'],
                        ['多久前登录','按本次接口取数时间计算，不是累计在线时长']])]
    mem = io.BytesIO()
    with zipfile.ZipFile(mem, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml', '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>' + ''.join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1,4)) + '</Types>')
        z.writestr('_rels/.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr('xl/workbook.xml', '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>' + ''.join(f'<sheet name="{name}" sheetId="{i}" r:id="rId{i}"/>' for i,(name,_) in enumerate(sheets,1)) + '</sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + ''.join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1,4)) + '<Relationship Id="rId4" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        z.writestr('xl/styles.xml', '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Microsoft YaHei"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Microsoft YaHei"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF273440"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="2"><xf numFmtId="49" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/><xf fontId="1" fillId="2" borderId="0" xfId="0" applyFill="1" applyFont="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
        for i,(_, rows) in enumerate(sheets,1):
            body = ''
            for n,row in enumerate(rows,1):
                body += f'<row r="{n}" ht="24" customHeight="1">' + ''.join(f'<c r="{chr(65+j)}{n}" s="{1 if n==1 else 0}" t="inlineStr"><is><t xml:space="preserve">{escape("".join(c for c in str(v) if ord(c)>=32 or c in "\n\t"))}</t></is></c>' for j,v in enumerate(row)) + '</row>'
            z.writestr(f'xl/worksheets/sheet{i}.xml', '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols><col min="1" max="1" width="36" customWidth="1"/><col min="2" max="2" width="26" customWidth="1"/><col min="3" max="4" width="14" customWidth="1"/><col min="5" max="5" width="40" customWidth="1"/><col min="6" max="8" width="25" customWidth="1"/><col min="9" max="9" width="24" customWidth="1"/></cols><sheetData>' + body + f'</sheetData><autoFilter ref="A1:{chr(64+len(rows[0]))}{len(rows)}"/></worksheet>')
    return mem.getvalue()
