import unittest
from pathlib import Path
import tempfile
from types import SimpleNamespace
from astrbot_plugin_food_fgo.group_reply import decorate_group_reply
from linux.patch_framework import patch_files


class GroupReplyTests(unittest.TestCase):
    def test_each_concurrent_event_keeps_its_own_reference(self):
        for ref,sender in [('REFIDX_alice','alice'),('REFIDX_bob','bob')]*3:
            for payload in ({'content':'进度','msg_type':0},{'media':{'file_info':'test'},'msg_type':7}):
                self.assertEqual(decorate_group_reply(payload,'进度',ref,sender),'进度')
                self.assertEqual(payload['message_reference']['message_id'],ref)

    def test_explicit_quote_is_preserved(self):
        payload={'message_reference':{'message_id':'REFIDX_explicit'}}
        decorate_group_reply(payload,'正文','REFIDX_incoming','alice')
        self.assertEqual(payload['message_reference']['message_id'],'REFIDX_explicit')

    def test_missing_reference_falls_back_to_recipient_in_same_bubble(self):
        for payload in ({'content':'进度'},{'markdown':{'content':'进度'}},{'msg_type':7,'media':{}}):
            text=decorate_group_reply(payload,'进度','','alice')
            self.assertEqual(text,'<qqbot-at-user id="alice" /> 进度')
            self.assertNotIn('message_reference',payload)
            self.assertEqual(payload.get('markdown',{}).get('content',payload.get('content')),text)
            self.assertEqual(decorate_group_reply(payload,text,'','alice'),text)

    def test_missing_or_invalid_sender_cannot_inject_markup(self):
        for sender in ('','<all>','alice" />bad'):
            payload={};self.assertEqual(decorate_group_reply(payload,'正文','',sender),'正文')
            self.assertEqual(payload,{})

class FrameworkReplyTests(unittest.IsolatedAsyncioTestCase):
    async def test_framework_patch_applies_to_group_only_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            stage=root/'core/pipeline/whitelist_check/stage.py';stage.parent.mkdir(parents=True)
            stage.write_text('async def process(self,event):\n        # 检查是否在白名单\n        pass\n',encoding='utf-8')
            (root/'core/event_bus.py').write_text('def log(event):\n    print(event.get_message_outline())\n    print(event.get_message_outline())\n')
            path=root/'core/platform/sources/qqofficial/qqofficial_message_event.py';path.parent.mkdir(parents=True)
            path.write_text('''class QQOfficialMessageEvent:
    def _extract_self_ref_idx(source): return source.ref
    def get_sender_id(self): return 'alice'
    async def build(self,source,payload,plain_text):
        ret = None

        match source:
            case _: return payload,plain_text
''')
            patch_files(root);first=path.read_text();patch_files(root)
            self.assertEqual(first,path.read_text())
            class Group:
                ref='REFIDX_alice'
            namespace={'botpy':SimpleNamespace(message=SimpleNamespace(GroupMessage=Group))}
            exec(compile(first,str(path),'exec'),namespace)
            event=namespace['QQOfficialMessageEvent']()
            payload,_=await event.build(Group(),{},'结果')
            self.assertEqual(payload['message_reference']['message_id'],'REFIDX_alice')
            payload,_=await event.build(object(),{},'私聊结果')
            self.assertEqual(payload,{})

if __name__=='__main__': unittest.main()
