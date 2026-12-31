"""Encrypted, QQ-owned account catalogue. Legacy credential files stay intact."""
import copy
import hashlib
import json
import time
from pathlib import Path
from uuid import uuid4
from .account_store import AccountStore
from .secret_store import protect, unprotect
from .process_lock import operation_lock

def admin_binding(book, reminders, key, value, remove=False):
    """Called only after administrator authentication and origin checks."""
    import hmac, re
    from datetime import datetime, timezone, timedelta
    from .process_lock import account_operation_lock
    uid = str(value.get('uid','')).strip()
    if not re.fullmatch('[0-9]{5,16}', uid):
        raise ValueError('请填写完整的游戏 UID。')
    if remove and value.get('confirm') != uid:
        raise ValueError('请再次输入该 UID 确认。')
    def identify(owner, item):
        rec = book.store.load(item['key']) or {}
        current = str((rec.get('game_session') or {}).get('friend_uid') or rec.get('friend_uid') or '')
        when = rec.get('verified_at') or 0
        rec.clear()
        if current != uid:
            return None
        data = json.dumps([owner,item['key'],item['id'],item['server'],uid,when]).encode()
        token = hmac.new(key.encode(), b'unbind:'+data, 'sha256').hexdigest()
        stamp = datetime.fromtimestamp(when,timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S') if when else '未知'
        return token,stamp
    results = []
    for path in book.directory.glob('*.bin'):
        catalog = json.loads(unprotect(path.read_bytes(),'FGO account book'))
        owner = catalog['owner']
        if book._path(owner) != path:
            raise ValueError('账号目录异常，已停止操作。')
        for item in catalog['accounts']:
            match = identify(owner,item)
            if not match:
                continue
            token,stamp = match
            if remove:
                if token != value.get('token'):
                    continue
                lock = book.root/'game-locks'/('binding-owner-'+hashlib.sha256(owner.encode()).hexdigest()+'.lock')
                with operation_lock(lock), account_operation_lock(book.root,item['key']):
                    fresh = book.resolve(owner,item['id'])
                    if fresh != item or identify(owner,fresh) != match:
                        raise ValueError('绑定已变化，请重新查询。')
                    book.action(owner,'delete',item['id'])
                return {'removed':True}
            with reminders.db() as db:
                row = db.execute('SELECT qq FROM qq_identities WHERE owner=?',(owner,)).fetchone()
            results.append(dict(token=token,verified=stamp,qq=('尾号 '+str(row[0])[-4:] if row else '未关联号码'),
                                label=item['label'],server=item['server'],default=catalog['default']==item['id']))
    if remove:
        raise ValueError('绑定已失效，请重新查询。')
    return {'rows':sorted(results,key=lambda r:r['verified'])}

class AccountBook:
    LIMIT=3
    def __init__(self,root):
        self.root=Path(root);self.directory=self.root/'account-books'
        self.directory.mkdir(parents=True,exist_ok=True)
        self.store=AccountStore(self.root/'fgo-credentials')

    def _path(self,owner):
        if not owner:raise ValueError('缺少 QQ 身份')
        return self.directory/(hashlib.sha256(owner.encode()).hexdigest()+'.bin')

    def _read(self,owner):
        path=self._path(owner)
        if path.exists():
            value=json.loads(unprotect(path.read_bytes(),'FGO account book'))
            if value.get('owner')!=owner:raise ValueError('账号归属不匹配')
            if value['accounts']:return value
            legacy=self.store.load(owner)
            if legacy and self.verified(legacy):
                value.update(default='cn1',accounts=[{'id':'cn1','key':owner,'region':'cn','server':legacy.get('server','ios'),'label':'国服1'}],counters={'cn':1,'jp':0})
            if legacy:legacy.clear()
            return value
        value={'owner':owner,'default':None,'accounts':[],'counters':{'cn':0,'jp':0}}
        legacy=self.store.load(owner)
        if legacy and self.verified(legacy):
            value.update(default='cn1',accounts=[{'id':'cn1','key':owner,'region':'cn','server':legacy.get('server','ios'),'label':'国服1'}],counters={'cn':1,'jp':0})
        if legacy:legacy.clear()
        return value

    def _write(self,value):
        path=self._path(value['owner']);tmp=path.with_suffix('.'+uuid4().hex+'.tmp')
        tmp.write_bytes(protect(json.dumps(value,ensure_ascii=False).encode(),'FGO account book'))
        tmp.replace(path)

    def catalogue(self,owner):
        with operation_lock(self._path(owner).with_suffix('.lock')):
            path=self._path(owner)
            before=json.loads(unprotect(path.read_bytes(),'FGO account book')) if path.exists() else None
            value=self._read(owner)
            # Read-only lookups never rewrite an existing catalogue.
            if before!=value:self._write(value)
            return value

    def resolve(self,owner,selector=None):
        value=self.catalogue(owner)
        selector=(selector or value['default'] or '').strip()
        matches=[a for a in value['accounts'] if selector in (a['id'],a['label'])]
        if len(matches)!=1:raise ValueError('没有这个账号，请发送「我的账号」查看编号。')
        return dict(matches[0])

    def public(self,owner):
        value=self.catalogue(owner);items=[]
        for a in value['accounts']:
            record=self.store.load(a['key']) or {};session=record.get('game_session') or {}
            items.append({'id':a['id'],'label':a['label'],'server':a['server'],'region':a['region'],
                'uid':str(session.get('friend_uid') or record.get('friend_uid') or ''),
                'status':record.get('status','待登录'),'default':value['default']==a['id']})
            record.clear()
        return items

    @staticmethod
    def verified(record):
        session=(record or {}).get('game_session') or {}
        return bool(str(session.get('friend_uid','')).isdigit() and (session.get('server') or (record or {}).get('server')) in ('ios','android','jp'))

    def add(self,owner,server,account='',password='',jp=None,account_id=None,verified_record=None):
        if server not in ('ios','android','jp'):raise ValueError('区服无效')
        if not self.verified(verified_record) or verified_record['game_session']['server']!=server:
            raise ValueError('必须先验证游戏登录成功并取得 UID，才能保存绑定。')
        if server!='jp' and (verified_record.get('account')!=account or verified_record.get('password')!=password):
            raise ValueError('待保存的账号密码与已验证记录不一致。')
        if server=='jp' and (not jp or verified_record.get('jp')!=jp):raise ValueError('日服授权与已验证记录不一致。')
        with operation_lock(self._path(owner).with_suffix('.lock')):
            value=self._read(owner)
            if account_id:
                found=[a for a in value['accounts'] if a['id']==account_id]
                if len(found)!=1:raise ValueError('账号不存在或不属于当前 QQ')
                item=found[0]
                if item['server']!=server:raise ValueError('重新授权不能更改区服，请新增账号')
                previous=self.store.load(item['key']) or {}
                old_uid=(previous.get('game_session') or {}).get('friend_uid') or previous.get('friend_uid')
                previous.clear()
                if old_uid and str(old_uid)!=str(verified_record['game_session']['friend_uid']):
                    raise ValueError('重新授权仅限原 UID，换号请新增账号或联系管理员解绑。')
            else:
                identity='jp:'+str(jp['userId']) if server=='jp' else account.strip().casefold()
                for existing in value['accounts']:
                    old=self.store.load(existing['key']) or {}
                    duplicate=existing['server']==server and str(old.get('account','')).strip().casefold()==identity
                    old.clear()
                    if duplicate:raise ValueError('这个账号区服已经绑定为'+existing['label']+'，请使用重新授权。')
                if len(value['accounts'])>=self.LIMIT:raise ValueError('每个 QQ 最多绑定3个账号，请联系管理员解绑一个。')
                region='jp' if server=='jp' else 'cn';value['counters'][region]+=1;n=value['counters'][region]
                item={'id':region+str(n),'key':'profile:'+uuid4().hex,'region':region,'server':server,'label':('日服' if region=='jp' else '国服')+str(n)}
                value['accounts'].append(item)
                if not value['default']:value['default']=item['id']
            record=copy.deepcopy(verified_record);record.update(member=item['key'],server=server,verified_at=time.time(),status='游戏登录已验证，绑定成功。')
            path=self.store._path(item['key']);old_blob=path.read_bytes() if path.exists() else None
            try:
                self.store._write(item['key'],record)
                try:self._write(value)
                except Exception:
                    if old_blob is None:path.unlink(missing_ok=True)
                    else:
                        restore=path.with_suffix('.'+uuid4().hex+'.tmp');restore.write_bytes(old_blob);restore.replace(path)
                    raise
            finally:record.clear()
            return dict(item)

    def prune_unverified(self,owner):
        """Remove legacy failed entries without touching validated credentials."""
        with operation_lock(self.root/'game-locks'/('binding-owner-'+hashlib.sha256(owner.encode()).hexdigest()+'.lock')):
            with operation_lock(self._path(owner).with_suffix('.lock')):
                value=self._read(owner);removed=[];retained=[]
                for item in value['accounts']:
                    record=self.store.load(item['key']) or {}
                    (retained if self.verified(record) else removed).append(item)
                    record.clear()
                if not removed:return []
                value['accounts']=retained
                if value['default'] not in {a['id'] for a in retained}:value['default']=retained[0]['id'] if retained else None
                for region in ('cn','jp'):
                    value['counters'][region]=max([int(a['id'][len(region):]) for a in retained if a['region']==region]+[0])
                self._write(value)
                for item in removed:self.store.delete(item['key'])
                return [item['id'] for item in removed]

    def action(self,owner,kind,account_id):
        with operation_lock(self._path(owner).with_suffix('.lock')):
            value=self._read(owner)
            found=[a for a in value['accounts'] if a['id']==account_id or a['label']==account_id]
            if len(found)!=1:raise ValueError('账号不存在或不属于当前 QQ')
            item=found[0]
            if kind=='default':value['default']=item['id']
            elif kind=='delete':
                # Caller holds this target's operation lock before deletion.
                self.store.delete(item['key']);value['accounts'].remove(item)
                if value['default']==item['id']:value['default']=value['accounts'][0]['id'] if value['accounts'] else None
            else:raise ValueError('账号操作无效')
            self._write(value)
