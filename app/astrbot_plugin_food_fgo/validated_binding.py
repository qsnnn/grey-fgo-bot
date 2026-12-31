"""Verify credentials in memory; commit only a fully authenticated game record."""
import copy
import hashlib
import time
from contextlib import contextmanager
from uuid import uuid4
from .process_lock import operation_lock,account_operation_lock

class MemoryAccountStore:
    def __init__(self,key,record):self.key=key;self.record=copy.deepcopy(record)
    def load(self,key):
        if key!=self.key:raise ValueError('Invalid draft key')
        return copy.deepcopy(self.record)
    def _write(self,key,record):
        if key!=self.key:raise ValueError('Invalid draft key')
        self.record=copy.deepcopy(record)
    def set_status(self,key,message):
        if key!=self.key:raise ValueError('Invalid draft key')
        self.record['status']=message
    def clear(self):self.record.clear()

class BindingAttempt:
    def __init__(self,book,owner,value):
        self.book=book;self.owner=owner;self.value=copy.deepcopy(value);self.key='draft:'+uuid4().hex
        server=value['server'];account='jp:'+str(value['jp']['userId']) if server=='jp' else value['account']
        record={'member':self.key,'server':server,'account':account,'status':'正在验证登录。'}
        if server=='jp':record['jp']=copy.deepcopy(value['jp'])
        else:record['password']=value['password']
        existing=book.resolve(owner,value['accountId']) if value.get('accountId') else None
        if existing:
            if existing['server']!=server:raise ValueError('重新授权不能更改区服。')
            old=book.store.load(existing['key']) or {}
            if old.get('account','').casefold()==account.casefold() and book.verified(old):
                # Only retain the expected UID, never reuse an old SDK credential
                # to validate a newly submitted password.
                record['game_session']=copy.deepcopy(old['game_session'])
            old.clear()
        self.store=MemoryAccountStore(self.key,record);record.clear();self.committed=False
    def commit(self,result):
        record=self.store.load(self.key)
        try:
            if result.get('kind')!='ready' or str(result.get('friend_uid',''))!=str((record.get('game_session') or {}).get('friend_uid','')):
                raise ValueError('登录尚未验证成功，绑定未保存。')
            v=self.value
            profile=self.book.add(self.owner,v['server'],v.get('account',''),v.get('password',''),jp=v.get('jp'),account_id=v.get('accountId'),verified_record=record)
            self.committed=True
            return profile
        finally:record.clear()
    def clear(self):self.store.clear();self.value.clear()

@contextmanager
def binding_attempt(book,owner,value):
    root=book.root;identity='jp:'+str(value['jp']['userId']) if value['server']=='jp' else value['account']
    with operation_lock(root/'game-locks'/('binding-owner-'+hashlib.sha256(owner.encode()).hexdigest()+'.lock')):
        existing=book.resolve(owner,value['accountId']) if value.get('accountId') else None
        key=existing['key'] if existing else 'draft:'+uuid4().hex
        with account_operation_lock(root,key,account=identity):
            attempt=BindingAttempt(book,owner,value)
            try:yield attempt
            finally:attempt.clear()
