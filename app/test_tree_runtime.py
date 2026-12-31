import asyncio,tempfile,time,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
from astrbot_plugin_food_fgo.tree_runtime import start_tree_worker
from astrbot_plugin_food_fgo.tree_tasks import TreeTasks

class RuntimeTests(unittest.IsolatedAsyncioTestCase):
 async def test_scheduled_exchange_uses_frozen_account_and_never_retries_uncertain_result(self):
  for result,status in [({'confirmed':True,'exchanged':1,'message':'mock success'},'done'),({'kind':'result','message':'结果无法确认'},'error')]:
   with self.subTest(status=status),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp);store=TreeTasks(root);now=time.time()
    ident=store.reserve('owner','group','saved-key','国服1',[now-.1],now=now-1)[0]
    notified=asyncio.Event()
    async def notice(*args):notified.set()
    plugin=SimpleNamespace(policy=SimpleNamespace(allows=lambda *a:True),_cn_api_request=AsyncMock(return_value=result))
    with patch('astrbot_plugin_food_fgo.tree_runtime.AccountBook.resolve',return_value={'key':'saved-key'}),patch('astrbot_plugin_food_fgo.tree_runtime.notify',side_effect=notice):
     worker=start_tree_worker(plugin,root)
     await asyncio.wait_for(notified.wait(),2)
     self.assertEqual(plugin._cn_api_request.await_args.args,('saved-key',))
     self.assertEqual(store.listing('owner')[0]['status'],status)
     self.assertIsNone(store.claim())
     worker.cancel();await asyncio.gather(worker,return_exceptions=True)
     restarted=start_tree_worker(plugin,root);await asyncio.sleep(.02)
     restarted.cancel();await asyncio.gather(restarted,return_exceptions=True)
     self.assertEqual(plugin._cn_api_request.await_count,1)
 async def test_changed_binding_does_not_log_in(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);store=TreeTasks(root);now=time.time();store.reserve('owner','group','old','国服1',[now-.1],now=now-1)
   done=asyncio.Event()
   async def notice(*args):done.set()
   plugin=SimpleNamespace(policy=SimpleNamespace(allows=lambda *a:True),_cn_api_request=AsyncMock())
   with patch('astrbot_plugin_food_fgo.tree_runtime.AccountBook.resolve',return_value={'key':'new'}),patch('astrbot_plugin_food_fgo.tree_runtime.notify',side_effect=notice):
    worker=start_tree_worker(plugin,root);await asyncio.wait_for(done.wait(),2);worker.cancel();await asyncio.gather(worker,return_exceptions=True)
    plugin._cn_api_request.assert_not_awaited();self.assertEqual(store.listing('owner')[0]['status'],'error')
if __name__=='__main__':unittest.main()
