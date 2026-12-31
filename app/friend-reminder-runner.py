"""Read saved friend sessions on a schedule. Never rebind or solve CAPTCHAs."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import time

ROOT=Path(__file__).resolve().parent


def module(name,filename):
    spec=importlib.util.spec_from_file_location(name,ROOT/filename)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def fetch_friends(account):
    from astrbot_plugin_food_fgo.account_store import AccountStore
    from astrbot_plugin_food_fgo.process_lock import account_operation_lock
    w=module('reminder_worker','fgo-cn-apple-worker.py')
    f=module('reminder_export','friend-export.py')
    with account_operation_lock(ROOT/'data/astrbot',account['key']):
        record=AccountStore(ROOT/'data/astrbot/fgo-credentials').load(account['key']) or {}
        params={};client=None
        try:
            session=record.get('game_session') or {}
            if str(session.get('friend_uid'))!=account['uid'] or session.get('server')!=account['server']:
                raise ValueError('已保存会话不可用，请在绑定页授权；定时任务不会修改绑定。')
            config=w.load_profile(Path(os.environ.get('FGO_PROTOCOL_FILE',w.SOURCE/'game-protocol.json')))
            client=w.GameClient(config,account['server']);params=dict(session['params']);params['lastAccessTime']=str(int(time.time()))
            root=f.fetch_friend_response(client,params)
            reply=(root.get('response') or [{}])[0]
            if str(reply.get('resCode'))=='88':raise ValueError('游戏会话已失效，请在账号页面完成授权后重试；本次未推送，定时任务未修改绑定。')
            return f.friend_report(root,account['uid'])
        finally:
            params.clear();record.clear()
            if client:client.__dict__.clear()


def send_reminder(rule,matches):
    result=subprocess.run(['node',str(ROOT/'send-friend-reminder.mjs')],cwd=ROOT,
        input=json.dumps(dict(id=rule['id'],revision=rule['revision'],group=rule['group_id'],threshold=rule['threshold'],source_uid=rule['uid'],matches=matches)),
        text=True,capture_output=True,timeout=180)
    if result.returncode:raise RuntimeError(result.stderr.strip()[:200] or 'QQ群推送未确认成功')


def send_mention_test(qq,group,request_id):
    result=subprocess.run(['node',str(ROOT/'send-friend-reminder.mjs')],cwd=ROOT,
        input=json.dumps(dict(operation='test_mention',qq=qq,group=group,request_id=request_id)),
        text=True,capture_output=True,timeout=35)
    if result.returncode:raise ValueError(result.stderr.strip()[:200] or '测试发送未确认成功')
    return json.loads(result.stdout.strip())


if __name__=='__main__':
    from astrbot_plugin_food_fgo.group_policy import GroupPolicy
    from astrbot_plugin_food_fgo.friend_reminders import FriendReminders
    store=FriendReminders(ROOT,GroupPolicy(ROOT/'data/astrbot/group-policy.sqlite'))
    while True:
        try: store.tick(fetch_friends,send_reminder)
        except Exception: print('Friend reminder tick failed; no automatic send retry.',flush=True)
        time.sleep(15)
