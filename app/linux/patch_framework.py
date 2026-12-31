"""Version-checked privacy and live-policy adapter for AstrBot 4.29.4."""
import importlib.util
from pathlib import Path

GROUP_CODE = '''        # QQ live administrator group policy
        if event.get_platform_name() == "qq_official" and event.get_message_type() == MessageType.GROUP_MESSAGE:
            try:
                import os
                import sys
                from pathlib import Path
                project = Path(os.environ["FOOD_FGO_ROOT"])
                if str(project) not in sys.path: sys.path.insert(0,str(project))
                from astrbot_plugin_food_fgo.group_policy import GroupPolicy, seed_groups
                if not hasattr(self,"_food_fgo_policy"):
                    self._food_fgo_policy = GroupPolicy(project/"data/astrbot/group-policy.sqlite")
                    seed_groups(self._food_fgo_policy,project)
                group_id=str(event.get_group_id() or "")
                self._food_fgo_policy.observe(group_id)
                if not self._food_fgo_policy.allows(group_id): event.stop_event()
                return
            except Exception:
                logger.warning("QQ group policy unavailable; group request stopped.")
                event.stop_event()
                return

'''
PRIVATE_CODE = '''        # QQ private binding commands
        if event.get_platform_name()=="qq_official" and event.get_message_type()==MessageType.FRIEND_MESSAGE:
            command=event.message_str.splitlines()[0].strip().removeprefix('/').strip().casefold() if event.message_str else ""
            if command in {"绑定兑换","国服ios","国服安卓","绑定兑换 ios","绑定兑换 安卓","绑定兑换 android","绑定状态","删除兑换密码","兑换联调","绑定账号","首次绑定","绑定网站"} or command.startswith("确认绑定 "):
                return

'''

MEMBERSHIP_CODE = '''    # QQ group membership discovery
    async def _record_group_membership(self, event, joined):
        try:
            import os
            import sys
            from pathlib import Path
            project = Path(os.environ["FOOD_FGO_ROOT"])
            if str(project) not in sys.path: sys.path.insert(0, str(project))
            from astrbot_plugin_food_fgo.group_discovery import record_membership
            await asyncio.to_thread(record_membership, project, str(event.group_openid or ""), joined)
            logger.info("QQ group membership registered; administrator permissions preserved.")
        except Exception:
            logger.warning("QQ group membership registration failed; no permissions granted.")

    async def on_group_add_robot(self, event):
        await self._record_group_membership(event, True)

    async def on_group_del_robot(self, event):
        await self._record_group_membership(event, False)

'''

GROUP_REPLY_CODE = '''        # QQ group automatic per-event reply reference
        if isinstance(source, botpy.message.GroupMessage):
            from astrbot_plugin_food_fgo.group_reply import decorate_group_reply
            plain_text = decorate_group_reply(
                payload, plain_text,
                QQOfficialMessageEvent._extract_self_ref_idx(source),
                self.get_sender_id(),
            )

'''

def patch_files(root):
    root=Path(root)
    bus=root/'core/event_bus.py'
    text=bus.read_text(encoding='utf-8')
    outline='event.get_message_outline()'
    replacement='("[private message]" if event.get_platform_name() == "qq_official" and event.is_private_chat() else event.get_message_outline())'
    if replacement not in text:
        if text.count(outline)!=2: raise RuntimeError('Unknown AstrBot event logging layout')
        text=text.replace(outline,replacement)
        compile(text,str(bus),'exec')
        bus.write_text(text,encoding='utf-8')
    path=root/'core/pipeline/whitelist_check/stage.py'
    text=path.read_text(encoding='utf-8')
    anchor='        # 检查是否在白名单'
    if '        # QQ live administrator group policy' not in text:
        if text.count(anchor)!=1: raise RuntimeError('Unknown AstrBot allowlist layout')
        code=GROUP_CODE+('' if '# QQ private binding commands' in text else PRIVATE_CODE)
        text=text.replace(anchor,code+anchor)
        compile(text,str(path),'exec')
        path.write_text(text,encoding='utf-8')
    adapter=root/'core/platform/sources/qqofficial/qqofficial_platform_adapter.py'
    if adapter.exists():
        text=adapter.read_text(encoding='utf-8')
        if '# QQ group membership discovery' not in text:
            anchor='    # 收到群消息\n'
            if text.count(anchor)!=1 or 'async def on_group_add_robot(' in text:
                raise RuntimeError('Unknown QQ official group lifecycle layout')
            text=text.replace(anchor,MEMBERSHIP_CODE+anchor)
            compile(text,str(adapter),'exec')
            adapter.write_text(text,encoding='utf-8')
    event_path=root/'core/platform/sources/qqofficial/qqofficial_message_event.py'
    if event_path.exists():
        text=event_path.read_text(encoding='utf-8')
        if '# QQ group automatic per-event reply reference' not in text:
            anchor='        ret = None\n\n        match source:'
            if text.count(anchor)!=1 or 'def _extract_self_ref_idx(' not in text:
                raise RuntimeError('Unknown QQ official outgoing reference layout')
            text=text.replace(anchor,GROUP_REPLY_CODE+anchor)
            compile(text,str(event_path),'exec')
            event_path.write_text(text,encoding='utf-8')

if __name__=='__main__':
    patch_files(Path(importlib.util.find_spec('astrbot').origin).parent)
