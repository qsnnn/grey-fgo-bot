"""Use the existing account/API locks; never retry an uncertain purchase."""
import asyncio,json,time
from .account_book import AccountBook
from .tree_tasks import TreeTasks,exchange_reply,when_text

async def notify(root,store,job,text):
    process=await asyncio.create_subprocess_exec('node',str(root/'send-tree-task.mjs'),cwd=root,
        stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.DEVNULL,stderr=asyncio.subprocess.PIPE)
    try:
        _,error=await asyncio.wait_for(process.communicate(json.dumps({'id':job['id'],'text':text}).encode()),35)
        store.notice(job['id'],'sent' if process.returncode==0 else 'failed')
    except Exception:
        store.notice(job['id'],'failed')
    finally:
        if process.returncode is None:process.kill();await process.wait()

def start_tree_worker(plugin,root):
    store=TreeTasks(root);store.interrupted()
    async def execute(job):
        try:
            if time.time()-job['due']>600:
                text='⏰ 已错过预约时间10分钟以上，本次未登录或兑换。请重新预约。';status='missed'
            elif not plugin.policy.allows(job['group_id'],'schedule_create'):
                text='本群已关闭预约兑换，定时任务未执行。';status='error'
            else:
                profile=AccountBook(root/'data/astrbot').resolve(job['owner'],job['label'])
                if profile['key']!=job['account_key']:raise ValueError('账号绑定已变更，任务已停止，请重新预约。')
                class Event:
                    message_str='预约'
                    def is_private_chat(self):return False
                    def get_group_id(self):return job['group_id']
                    async def send(self,chain):
                        text=''.join(getattr(part,'text','') for part in getattr(chain,'chain',[]))
                        if text:await notify(root,store,job,'⏰ 预约'+str(job['number'])+'｜'+job['label']+'\n'+text)
                result=await plugin._cn_api_request(job['account_key'],event=Event(),quantity='all')
                text=exchange_reply(result,job['label']);status='done' if result.get('confirmed') or result.get('exchanged')==0 else 'error'
            store.finish(job['id'],status,text)
            await notify(root,store,job,'⏰ 预约'+str(job['number'])+'｜'+when_text(job['due'])+'\n'+text)
        except asyncio.CancelledError:
            store.finish(job['id'],'error','任务因服务停止而中断，兑换结果未确认；请核对库存，不会自动重兑。');raise
        except Exception as error:
            text=str(error) if isinstance(error,ValueError) else '定时任务中断，结果未确认；请核对游戏库存，不会自动重兑。'
            store.finish(job['id'],'error',text);await notify(root,store,job,'⏰ 预约'+str(job['number'])+'\n'+text)
    async def loop():
        active=set()
        try:
            while True:
                active={task for task in active if not task.done()}
                while len(active)<3:
                    try:job=store.claim()
                    except Exception:break
                    if not job:break
                    active.add(asyncio.create_task(execute(job)))
                await asyncio.sleep(2)
        finally:
            for task in active:task.cancel()
            await asyncio.gather(*active,return_exceptions=True)
    return asyncio.create_task(loop())
