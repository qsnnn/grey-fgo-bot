"""JP-only account login, statistics and bronze-apple exchange worker."""
import argparse
import base64
import json
from pathlib import Path
import sys
import time
from astrbot_plugin_food_fgo.account_store import AccountStore
from astrbot_plugin_food_fgo.jp_client import JpClient,inventory
from astrbot_plugin_food_fgo.process_lock import account_operation_lock

ROOT=Path(__file__).resolve().parent

def operate(member,quantity='all',statistics=False,check=False,store_override=None):
    store=store_override if store_override is not None else AccountStore(ROOT/'data/astrbot/fgo-credentials');record=store.load(member)
    if not record or record.get('server')!='jp' or not record.get('jp'):
        return {'kind':'no_session','message':'日服账号尚未绑定，请从账号管理页导入日服账号文件。'}
    try:
        client=JpClient(record['jp'],ROOT/'data/astrbot')
        data=client.post('login/top');before=inventory(data)
        old=record.get('game_session',{})
        if old.get('friend_uid') and old['friend_uid']!=before['uid']:
            return {'kind':'result','message':'日服角色与绑定记录不一致，已停止操作。'}
        record['game_session']={'server':'jp','friend_uid':before['uid'],'apple_count':before['apples'],'action_ready':True}
        record['status']='日服登录已验证。';store._write(member,record)
        if check:return {'kind':'ready','server':'jp','friend_uid':before['uid'],'apple_count':before['apples']}
        if statistics:
            from astrbot_plugin_food_fgo.platform_paths import exporter_source
            sys.path.insert(0,str(exporter_source()/'src'))
            from fgo_local_exporter.statistics import export_statistics
            body,_=export_statistics(data,allow_jp=True)
            return {'kind':'statistics','server':'jp','friend_uid':before['uid'],'data':base64.b64encode(body).decode()}
        available=min(before['ap']//40,before['saplings'])
        count=available if quantity=='all' else min(available,1)
        if not count:return {'kind':'result','exchanged':0,'resources':before.get('resources'),'message':f'日服 UID {before["uid"]}：AP {before["ap"]}，苗木 {before["saplings"]}，当前无法兑换。'}
        purchase=client.post('shop/purchase',{'id':'13000000','num':count})
        # Confirm the count from a new server inventory, not the HTTP status alone.
        after=inventory(client.post('login/top'))
        if after['uid']!=before['uid'] or after['apples']!=before['apples']+count:
            return {'kind':'result','message':'日服兑换请求已提交，但库存变化未确认；请核对游戏，暂勿重复提交。'}
        record['game_session']['apple_count']=after['apples'];record['status']=f'日服兑换成功：{before["apples"]}→{after["apples"]}'
        store._write(member,record)
        return {'kind':'result','confirmed':True,'resources':after.get('resources'),'exchanged':count,'server':'jp','friend_uid':before['uid'],'apple_before':before['apples'],'apple_after':after['apples'],'ap_before':before['ap'],'ap_after':after['ap'],
                'message':f'日服 UID {before["uid"]} 已兑换{count}个青苹果。\n库存：{before["apples"]} → {after["apples"]}；AP：{before["ap"]} → {after["ap"]}。'}
    except ValueError as error:
        return {'kind':'result','message':str(error)}
    except Exception:
        return {'kind':'result','message':'日服接口连接中断，结果无法确认。请核对游戏库存，暂勿重复提交。'}
    finally:record.clear()

def refresh_session(member,store_override=None,**_kwargs):
    return operate(member,check=True,store_override=store_override)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--member',required=True)
    parser.add_argument('--quantity',choices=('all','1'),default='all')
    for name in ('refresh','check','statistics'):parser.add_argument('--'+name,action='store_true')
    parser.add_argument('--statistics-server',choices=('ios','android'))
    args=parser.parse_args();started=time.monotonic()
    if args.statistics_server:
        result={'kind':'result','message':'日服账号不能使用国服安卓或 iOS 区服覆盖。请发送「抓包 日服1」。'}
    else:
        with account_operation_lock(ROOT/'data/astrbot',args.member):
            result=operate(args.member,args.quantity,args.statistics,args.check or args.refresh)
    result.update(transport='direct_api',elapsed_seconds=round(time.monotonic()-started,3))
    print(json.dumps(result,ensure_ascii=False),flush=True)
