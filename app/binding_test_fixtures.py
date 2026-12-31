"""Synthetic successful login fixtures; never makes network requests."""
import copy
import hashlib

def verified_add(book,owner,server,account='',password='',jp=None,account_id=None):
    record={'server':server,'account':('jp:'+str(jp['userId'])) if server=='jp' else account,'password':password}
    if jp:record['jp']=copy.deepcopy(jp)
    record['game_session']={'server':server,'friend_uid':str(int(hashlib.sha256(record['account'].encode()).hexdigest()[:10],16)+1),'params':{'userId':'synthetic','usk':'synthetic'},'action_ready':True}
    if account_id:
        old=book.store.load(book.resolve(owner,account_id)['key']) or {}
        if old.get('account')==account and old.get('password')==password and old.get('game_session'):
            record['game_session']=copy.deepcopy(old['game_session']);record['game_session'].setdefault('server',server)
    return book.add(owner,server,account,password,jp=jp,account_id=account_id,verified_record=record)
