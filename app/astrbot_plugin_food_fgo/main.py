
import asyncio
import hmac
import hashlib
import time
import json
import os
import re
from pathlib import Path
import sqlite3
import sys
import unicodedata
from contextlib import closing
from uuid import uuid4

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, MessageChain, filter
from astrbot.api.message_components import At, Image, Plain
from astrbot.api.star import Context, Star
from .account_store import AccountStore
from .account_book import AccountBook
from .profile_command import split_profile_command
from .group_policy import MAX_LIMITS, GroupPolicy, classify, pig_command, seed_groups, BINDING_COMMAND, binding_command_text
from .task_runtime import TaskRuntime, QueueFull
from .process_lock import account_operation_lock
from .platform_paths import stat_python
from .food_catalog import FoodCatalog
from .food_scope import food_origin
from .online_tasks import COMMAND as ONLINE_COMMAND, Online, online_loop


PROJECT = Path(os.environ.get("FOOD_FGO_ROOT", Path(__file__).resolve().parent.parent))
HELP_CARD = PROJECT / "images" / "help-card.png"
GROUP_SETTINGS = {"aiocqhttp": "ASTRBOT_TEST_GROUP", "qq_official": "ASTRBOT_TEST_GROUP_OPENID"}
CAPTURE_COMMAND = r"(?i)^/?(?:FGO\s+)?(?:羁绊圣晶石(?:\s*(?:ios|安卓))?|抓包(?:\s*(?:安卓|ios)|\s*[-－—]\s*(?:(?:素材|羁绊|图鉴|强度(?:\s*[5五]星)?|[5五]星(?:细明|明细)|最[欧非]卡池(?:\s*(?:[1-5一二三四五]宝|全期|全部))?)(?:\s*(?:ios|安卓))?|扫码(?:\s*(?:ios|安卓))?|账号密码登录|账号密码))?)(?:\s+(?:国服|日服)[1-9][0-9]*)?\s*$"
APPLE_COMMAND = r"^/?(?:兑换(?:\s*[1一]\s*个)?(?:\s+(?:国服|日服)[1-9][0-9]*)?|兑换状态(?:\s+(?:国服|日服)[1-9][0-9]*)?|签到\s*[-－—]\s*绑定\s+[a-f0-9]{16})\s*$"
CAPTURE_COMMAND += r"|^/?(?:FGO\s+)?(?:羁绊圣晶石|抓包(?:\s*[-－—]\s*(?:素材|羁绊|图鉴|强度(?:\s*[5五]星)?|[5五]星(?:细明|明细)|最[欧非]卡池(?:\s*(?:[1-5一二三四五]宝|全期|全部))?))?)\s+(?:国服|日服)[1-9][0-9]*\s+(?:ios|安卓)\s*$"
FIXED_COMMAND = (
    r"(?i)^/?(?:help|帮助|吃什么|今天吃什么|怎么做|今天吃了多少|"
    r"(?:番茄炒蛋|西红柿炒鸡蛋|番茄炒鸡蛋|番茄鸡蛋|蛋炒饭|鸡蛋炒饭)\s*怎么做|"
    r"做法\s+\S.*|我今天吃了.{1,240}|我想吃.{1,240}|"
    r"FGO(?:\s+.{1,240})?)[？?。！!]*$"
)


def command_text(value):
    return unicodedata.normalize('NFKC', value).strip().removeprefix('/').lstrip()


class FoodFgo(Star):
    async def initialize(self):
        self._services()
        from .daily_runtime import start_worker
        self._daily_worker=start_worker(PROJECT,self.policy)
        from .tree_runtime import start_tree_worker
        self._tree_worker=start_tree_worker(self,PROJECT)
        self._online_worker=asyncio.create_task(online_loop(self,PROJECT,logger))

    @filter.regex(ONLINE_COMMAND, priority=21000)
    async def online_command(self,event):
        event.stop_event()
        if event.get_platform_name()!='qq_official' or event.is_private_chat():return
        if not any(isinstance(part,At) and str(part.qq)==str(event.get_self_id()) for part in event.get_messages()):return
        if not self._group_allowed(event):return
        try:
            reply=Online(PROJECT).command(self,str(event.get_sender_id() or ''),str(event.get_group_id() or ''),
                str(event.message_obj.message_id or ''),command_text(event.message_str))
        except ValueError as exc:
            reply=str(exc)
        except Exception:
            reply='预约上线处理失败，请稍后查询「预约上线列表」。'
        if reply:await event.send(MessageChain(chain=[Plain(reply)]))

    @filter.regex(r'(?i)^/?(?:预约(?:列表)?(?:\s+.*)?|取消预约.*|fgo\s+(?:tree|种树|定时)(?:\s+.*)?)\s*$', priority=20000)
    async def tree_command(self,event):
        if re.fullmatch(ONLINE_COMMAND,command_text(event.message_str)):return
        event.stop_event()
        if event.get_platform_name()!='qq_official' or event.is_private_chat() or not self._group_allowed(event):return
        from .tree_tasks import TreeTasks,parse_times,task_list,when_text
        self._services();owner=str(event.get_sender_id());group=str(event.get_group_id());store=TreeTasks(PROJECT)
        try:
            text,selector=split_profile_command(command_text(event.message_str))
            legacy=re.fullmatch(r'fgo\s+(tree|种树|定时)(?:\s+(.*))?',text,re.I)
            if legacy:
                argument=legacy[2] or ''
                action='list' if legacy[1]=='定时' else 'reserve'
                if re.fullmatch(r'(?:cancel|取消)(?:\s+[a-f0-9]{8,12})?',argument,re.I):action='legacy_cancel'
                elif action=='reserve' and not argument:action='immediate'
            elif text.startswith('预约列表'):
                action='list';argument=text[len('预约列表'):].strip()
            elif text.startswith('取消预约'):
                action='cancel';argument=text[len('取消预约'):].strip()
            else:action='reserve';argument=text[len('预约'):].strip()
            if action=='list' and not argument:
                reply=task_list(store.listing(owner))
            elif action=='list':
                found=next((r for r in store.listing(owner) if str(r['number'])==argument or (legacy and r['id']==argument)),None)
                if not found:raise ValueError('未找到你的任务，或记录已超过7天保留期。')
                reply=task_list([found])+'\n\n'+(found['result'] or '任务尚未执行。')
            elif action=='legacy_cancel':
                ident=argument.split()[1] if len(argument.split())>1 else None
                reply=f'已取消 {store.cancel(owner,ident)} 个待执行任务。正在执行或已完成的任务不受影响。'
            elif action=='cancel':
                if argument in {'','全部','所有'}:count=store.cancel(owner)
                elif re.fullmatch(r'[1-9][0-9]*(?:\s*[,，、\s]\s*[1-9][0-9]*)*',argument):
                    count=store.cancel_numbers(owner,[int(n) for n in re.findall(r'\d+',argument)])
                else:raise ValueError('例如：取消预约1,2,3；取消全部待执行预约请发送“取消预约全部”。')
                reply=f'已取消 {count} 个待执行预约。已完成或已取消的预约不受影响。'
            elif action=='immediate':
                await self._apple_command(event,tree=True);return
            else:
                profile=self._profile(owner,selector)
                record=self.account_store.load(profile['key'])
                valid=AccountBook.verified(record)
                if record:record.clear()
                if not valid:raise ValueError('请先成功绑定游戏账号，再预约定时种树。')
                times=parse_times(argument);ids=store.reserve(owner,group,profile['key'],profile['label'],times,str(event.message_obj.message_id))
                reserved={r['id']:r for r in store.listing(owner)}
                lines=[f'🌱 已预约 {len(ids)} 次兑换｜{profile["label"]}（北京时间）']
                lines.extend(f'预约{reserved[ident]["number"]}｜{when_text(reserved[ident]["due"])}' for ident in ids)
                reply='\n'.join(lines+['到时兑换当前最多可换的青铜果实，每次执行后在创建预约的群里 @你发送结果。','每QQ每天最多3次，最远预约7天；需要官方验证时会发验证链接。','查看全部：预约列表\n取消指定：取消预约1,2,3\n取消全部：取消预约全部'])
        except (ValueError,QueueFull) as error:reply=str(error)
        except Exception:
            logger.warning('Tree task command failed; no credentials logged.')
            reply='预约处理未完成，请发送“预约列表”核对后再试。'
        await event.send(MessageChain(chain=[Plain(reply)]))

    @filter.event_message_type(filter.EventMessageType.GROUP_MESSAGE, priority=50000)
    async def capture_daily_message(self,event):
        if event.get_platform_name()!='qq_official' or event.is_private_chat():return
        self._services()
        if str(event.get_sender_id())==str(event.get_self_id()):return
        text=event.message_str or ''
        if re.match(r'^/?群日报',text.strip()):return
        from .group_daily import DailyReports,group_display_name
        raw=event.message_obj.raw_message
        name=group_display_name(raw,event.get_sender_name())
        try:
            await asyncio.to_thread(DailyReports(PROJECT,self.policy).ingest,str(event.get_group_id()),str(event.message_obj.message_id),str(event.get_sender_id()),name,text or '[图片或其他非文本消息]',bool(event.is_at_or_wake_command))
        except Exception:logger.warning('Group daily capture failed; no message body logged.')

    @filter.regex(r'^/?群日报(?:\s*[1-7]|订阅|取消订阅)?\s*$', priority=19000)
    async def group_daily_command(self,event):
        event.stop_event()
        if event.get_platform_name()!='qq_official' or event.is_private_chat() or not self._group_allowed(event):return
        from .group_daily import DailyReports
        store=DailyReports(PROJECT,self.policy);group=str(event.get_group_id());text=event.message_str.strip().removeprefix('/')
        try:
            if text.endswith(('订阅','取消订阅')):
                author=getattr(event.message_obj.raw_message,'author',None)
                if getattr(author,'member_role','') not in ('owner','admin'):raise ValueError('订阅开关请群主/群管理员操作，或由网站管理员在管理后台设置。')
                value=store.settings(group);subscribe=not text.endswith('取消订阅')
                store.configure(group,dict(enabled=value['enabled'] or subscribe,subscribed=subscribe,send_at=value['send_at'],revision=value['revision']))
                reply='已'+('订阅，每天北京时间 '+value['send_at']+' 发送。' if subscribe else '取消定时日报；采集开关可在后台管理。')
            else:
                if not store.settings(group)['enabled']:raise ValueError('本群尚未开启日报采集，请管理员先在后台开启。')
                match=re.search(r'([1-7])$',text);days=int(match.group(1)) if match else 1
                if not store.snapshot(group,days)['total']:raise ValueError('已开启采集，但暂时没有收到可用消息。请确认QQ群内机器人已开启“接收所有消息”；不会读取开启前的历史聊天。')
                store.queue(group,days,str(event.message_obj.message_id));reply=f'正在分析最近 {days} 天已采集的群消息，完成后只发送一张日报长图。'
        except ValueError as error:reply=str(error)
        await event.send(MessageChain(chain=[Plain(reply)]))

    def _services(self):
        if not hasattr(self, 'policy'):
            self.policy = GroupPolicy(PROJECT / 'data/astrbot/group-policy.sqlite')
            seed_groups(self.policy, PROJECT)
            for group in ([os.environ.get('ASTRBOT_TEST_GROUP_OPENID','')] + os.environ.get('ASTRBOT_ADDITIONAL_GROUP_OPENIDS','').split(',')):
                if group: self.policy.observe(group,enabled=True)
        if not hasattr(self, 'tasks'):
            self.tasks = TaskRuntime(self.policy)

    def _group_allowed(self, event):
        self._services()
        return self.policy.allows(str(event.get_group_id() or ''))

    @filter.button_action(priority=41000)
    async def pig_buttons(self,event):
        action = event.get_button_interaction().action_id or ''
        if action.startswith('qqpig_') or action in ('qqpanel-pig','qqpanel:pig'):
            self._services()
            if not self.policy.allows(str(event.get_group_id() or ''),'pig_play'):
                event.stop_event()

    @filter.event_message_type(filter.EventMessageType.GROUP_MESSAGE, priority=40000)
    async def group_permissions(self, event):
        if event.get_platform_name() != 'qq_official':
            return
        self._services()
        group = str(event.get_group_id() or '')
        self.policy.observe(group)
        command = classify(event.message_str)
        if command == 'pig_play':
            # QQ sends @bot /command with the slash still present. Dispatch once.
            event.stop_event()
            if not event.is_at_or_wake_command:
                return
            if not self.policy.allows(group,command):
                if self.policy.allows(group):
                    await event.send(event.plain_result('本群管理员已关闭今日猪猪。'))
                return
            plugin = self.context.get_registered_star('astrbot_plugin_qq_pig')
            if not plugin or not plugin.activated or not plugin.star_cls:
                await event.send(event.plain_result('今日猪猪暂时不可用。'))
                return
            action,arg = pig_command(event.message_str)
            handler = getattr(plugin.star_cls,'command_'+action)
            if action in ('atlas','rename'):
                await handler(event,arg)
            else:
                await handler(event)
            return
        if os.environ.get('QS_AI_ENABLED')=='0' and command in {'chat','food_recommend','food_recipe'} and event.is_at_or_wake_command:
            event.stop_event()
            await event.send(MessageChain(chain=[Plain('AI 网关尚未配置；资料查询、抓包和兑换等固定功能仍可使用。')]))
            return
        if not self.policy.allows(group, command):
            event.stop_event()
            if (self.policy.allows(group) and event.is_at_or_wake_command):
                await event.send(MessageChain(chain=[Plain('本群管理员已关闭这项功能或指令。')]))

    @filter.regex(r'^/?关联QQ\s+[a-fA-F0-9]{12}(?:\s|$)', priority=10000)
    async def link_qq_identity(self,event):
        event.stop_event()
        if event.get_platform_name()!='qq_official' or event.is_private_chat() or not self._group_allowed(event):return
        from .friend_reminders import FriendReminders
        try:
            code=re.search(r'关联QQ\s+([a-fA-F0-9]{12})',event.message_str).group(1)
            reply=await asyncio.to_thread(FriendReminders(PROJECT,self.policy).register_qq_mentioned,
                str(event.get_group_id()),code,event.message_obj.raw_message,event.get_self_id())
        except ValueError as error:reply=str(error)
        await event.send(MessageChain(chain=[Plain(reply)]))

    @filter.regex(r'^/?关联提醒\s+[a-fA-F0-9]{12}(?:\s|$)', priority=10000)
    async def link_friend_reminder(self,event):
        event.stop_event()
        if event.get_platform_name()!='qq_official' or event.is_private_chat() or not self._group_allowed(event):return
        from .friend_reminders import FriendReminders
        try:
            code=re.search(r'关联提醒\s+([a-fA-F0-9]{12})',event.message_str).group(1)
            reply=await asyncio.to_thread(FriendReminders(PROJECT,self.policy).link_mentioned_member,
                str(event.get_group_id()),code,event.message_obj.raw_message,event.get_self_id())
        except ValueError as error:reply=str(error)
        await event.send(MessageChain(chain=[Plain(reply)]))

    @filter.regex(r'^/?确认提醒\s+[a-fA-F0-9]{12}\s*$', priority=10000)
    async def confirm_friend_reminder(self,event):
        event.stop_event()
        if event.get_platform_name()=='qq_official' and not event.is_private_chat() and self._group_allowed(event):
            await event.send(MessageChain(chain=[Plain('成员本人无需确认，请管理员在后台查看“关联提醒”指令并 @ 目标成员。')]))

    async def _save_binding(self, member, callback):
        def save():
            with account_operation_lock(PROJECT / 'data/astrbot', member):
                return callback()
        return await asyncio.to_thread(save)

    def _profile(self,owner,selector=None):
        book=AccountBook(PROJECT/'data/astrbot')
        try:return book.resolve(owner,selector)
        except ValueError:
            if selector:raise
            return {'key':owner,'label':'国服1','server':'ios','region':'cn','id':'cn1'}

    @filter.regex(r'^/?(?:我的账号|默认账号\s+(?:国服|日服)[1-9][0-9]*)\s*$', priority=18000)
    async def account_management(self,event):
        event.stop_event()
        if event.get_platform_name()!='qq_official' or event.is_private_chat() or not self._group_allowed(event):return
        owner=str(event.get_sender_id());book=AccountBook(PROJECT/'data/astrbot')
        try:
            command=command_text(event.message_str)
            if command.startswith('默认账号 '):
                book.action(owner,'default',command.split()[-1]);reply='默认账号已设为'+command.split()[-1]+'。'
            else:
                rows=book.public(owner)
                reply='我的账号（最多3个）：\n'+'\n'.join(a['label']+(' · 默认' if a['default'] else '')+' · '+{'ios':'iOS','android':'安卓','jp':'日服'}[a['server']]+(' · UID '+a['uid'] if a['uid'] else '') for a in rows) if rows else '尚未绑定账号，请发送「绑定账号」打开账号管理页。'
        except ValueError as error:reply=str(error)
        await event.send(MessageChain(chain=[Plain(reply)]))

    @filter.regex(r'^/?小程序签到\s*$', priority=10000)
    async def checkin_card(self, event: AstrMessageEvent):
        event.stop_event()
        if event.is_private_chat() or not self._group_allowed(event):
            return
        from .checkin_assets import current_card
        image = current_card(PROJECT)
        if image is None:
            await event.send(MessageChain(chain=[Plain('当月签到图尚未更新，已暂停发送旧图；系统会自动检查官方动态。')]))
            return
        await event.send(MessageChain(chain=[Image.fromFileSystem(str(image))]))

    @filter.regex(r"^/?确认动态推送\s+[0-9a-f]{16}$", priority=10000)
    async def bind_bili_push(self, event: AstrMessageEvent):
        event.stop_event()
        if event.get_platform_name() != "qq_official" or event.is_private_chat():
            return
        root = PROJECT / "data" / "bili-preview"
        challenge = root / "qq-bind-code.txt"
        target = root / "qq-send.json"
        if target.exists() or not challenge.is_file():
            return
        if not hmac.compare_digest(event.message_str.split()[-1], challenge.read_text().strip()):
            return
        group = str(event.get_group_id())
        with target.open("x", encoding="utf-8") as output:
            json.dump({"platform": "food_fgo_qq", "group": group, "since": int(time.time())}, output)
        challenge.unlink()
        await event.send(MessageChain(chain=[Plain("官号动态推送已绑定。从下一条新动态开始发送。")]))

    def __init__(self, context: Context):
        super().__init__(context)
        self.bridge = None
        self.bridge_lock = asyncio.Lock()
        self.apple_lock = asyncio.Lock()
        self.food_catalog = FoodCatalog(PROJECT)
        self.capture_lock = asyncio.Lock()
        self.account_store = AccountStore(PROJECT / 'data' / 'astrbot' / 'fgo-credentials')
        self._services()
        self.bridges = [None] * MAX_LIMITS['bridge']
        self.bridge_slots = asyncio.LifoQueue()
        for index in range(len(self.bridges)): self.bridge_slots.put_nowait(index)

    @filter.on_llm_request()
    async def food_recommendation_prompt(self, event, request):
        content = command_text(event.message_str).rstrip("？?。！!")
        key = (food_origin(event), str(event.get_sender_id()))
        history = '\n'.join(message['content'] for message in request.contexts[-12:]
                            if message.get('role') == 'user' and isinstance(message.get('content'), str))
        prompt, recommendation = self.food_catalog.prompt(key, content, history)
        if prompt:
            request.system_prompt = (request.system_prompt or "") + '\n' + prompt
            event.set_extra('food_recommendation_pending', recommendation)

    @filter.on_llm_response()
    async def food_recommendation_response(self, event, response):
        if not event.get_extra('food_recommendation_pending') or response.role != 'assistant':
            return
        key = (food_origin(event), str(event.get_sender_id()))
        text, photo = self.food_catalog.accept(key, response.completion_text or '')
        response.completion_text = text
        if photo:
            event.set_extra('food_recommendation_photo', photo)

    @filter.on_decorating_result()
    async def food_recommendation_photo(self, event):
        photo = event.get_extra('food_recommendation_photo')
        result = event.get_result()
        if not photo or result is None:
            return
        if not any(isinstance(part, Image) for part in result.chain):
            result.chain.append(Image.fromFileSystem(photo))

    @filter.regex(BINDING_COMMAND, priority=18000)
    async def website_binding(self, event: AstrMessageEvent):
        if event.get_platform_name() != 'qq_official':
            return
        if not event.is_private_chat():
            if not self._group_allowed(event):
                return
        event.stop_event()
        member = str(event.get_sender_id() or '')
        if not member:
            return
        command = binding_command_text(event.message_str)
        if command is None:
            return
        arguments = ['--member', member]
        if command.startswith('确认绑定'):
            arguments += ['--confirm', command.split()[-1]]
        elif command.startswith('强度分析'):
            arguments += ['--strength-confirm',command.split()[-1]]
        elif command.startswith('报菜名'):
            if command == '报菜名':
                await event.send(MessageChain(chain=[Plain('五星从者报菜名\n' + os.environ.get("CONNECT_PUBLIC_ORIGIN","https://example.invalid").rstrip("/") + '/roll/\n开房或参与请用本人 QQ 验证并选择绑定账号。观战只需邀请码。请只确认自己网页生成的指令。')]))
                return
            arguments += ['--roll-confirm',command[len('报菜名'):].strip().upper()]
        elif command.startswith('好友导出 '):
            arguments += ['--friend-confirm',command.split()[-1]]
        elif command=='好友导出':
            arguments += ['--friends']
        if '--roll-confirm' in arguments:
            # Keep simultaneous room confirmations from spawning a process per seat.
            # Queue on this plugin's event loop only. Other features keep their own limits.
            if not hasattr(self, '_roll_confirm_slots'):
                self._roll_confirm_slots = asyncio.Semaphore(10)
                self._roll_confirm_count = 0
            if self._roll_confirm_count >= 200:
                await event.send(MessageChain(chain=[Plain('报菜名验证队列已满，请稍后再发本次指令。')]))
                return
            self._roll_confirm_count += 1
            try:
                await asyncio.wait_for(self._roll_confirm_slots.acquire(), timeout=45)
                try:
                    reply = await self._website_ticket(arguments)
                finally:
                    self._roll_confirm_slots.release()
            except asyncio.TimeoutError:
                reply = '报菜名验证等待超时，请重新发送本次指令。'
            finally:
                self._roll_confirm_count -= 1
        else:
            reply = await self._website_ticket(arguments)
        await event.send(MessageChain(chain=[Plain(reply)]))

    async def _website_ticket(self, arguments):
        process = await asyncio.create_subprocess_exec(
            sys.executable, str(PROJECT / 'connect-ticket.py'), *arguments,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            env={**os.environ, 'PYTHONIOENCODING': 'utf-8'},
        )
        try:
            output, _ = await asyncio.wait_for(process.communicate(), timeout=25)
            value = json.loads(output)
            reply = value.get('message', '绑定网站暂时不可用。')
            if value.get('url'):
                from .public_url import public_https_url
                if public_https_url(value['url']):
                    reply += '\n' + value['url']
                else:
                    reply = '公网绑定网站尚未配置完成，暂不发送绑定链接。请管理员配置公网HTTPS地址；已有绑定数据仍保留。'
        except Exception:
            reply = '绑定网站暂时连接失败，请稍后重试。'
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
        return reply

    @filter.event_message_type(filter.EventMessageType.PRIVATE_MESSAGE, priority=20000)
    async def private_account_binding(self, event: AstrMessageEvent):
        try:
            await self._private_account_binding(event)
        except QueueFull as error:
            event.stop_event()
            event.message_str = ''
            await event.send(MessageChain(chain=[Plain(str(error))]))

    async def _private_account_binding(self, event: AstrMessageEvent):
        if event.get_platform_name() != 'qq_official':
            return
        message = event.message_str
        command = command_text(message.splitlines()[0]) if message else ''
        server_choices = {'国服ios': 'ios', '国服安卓': 'android',
                          '绑定兑换 ios': 'ios', '绑定兑换 安卓': 'android',
                          '绑定兑换 android': 'android'}
        chosen_server = server_choices.get(unicodedata.normalize('NFKC', command).casefold())
        if chosen_server:
            command = '选择区服' if len(message.splitlines()) == 1 else '绑定兑换'
        if command not in {'选择区服', '绑定兑换', '绑定状态', '删除兑换密码'}:
            return
        event.stop_event()
        member = str(event.get_sender_id() or '')
        if not member:
            return
        self._services()
        async with self.tasks.member(member):
            book=AccountBook(PROJECT/'data/astrbot')
            try:profile=book.resolve(member)
            except ValueError:profile=None
            target=profile['key'] if profile else member
            if command == '选择区服':
                if profile and profile['server']!=chosen_server:
                    await event.send(MessageChain(chain=[Plain('默认账号的区服已经固定。新增其他区服请发送「绑定账号」，在网页里新增账号。')]))
                    return
                await self._save_binding(target, lambda: self.account_store.choose_server(target, chosen_server))
                label = 'iOS' if chosen_server == 'ios' else '安卓'
                reply = ('已选择国服 ' + label + '。请在同一条私聊中发送三行，'
                         '第一行「绑定兑换」，第二行账号，第三行密码。')
            elif command == '绑定兑换':
                parts = message.splitlines()
                stored = self.account_store.load(target) or {}
                server = chosen_server or stored.get('server')
                stored.clear()
                if server not in {'ios', 'android'}:
                    reply = '首次绑定请先选择区服，回复「国服iOS」或「国服安卓」。选好后再发送账号密码。'
                elif len(parts) != 3 or not parts[1].strip() or not parts[2]:
                    label = 'iOS' if server == 'ios' else '安卓'
                    reply = ('当前区服为国服 ' + label + '。请在同一条私聊中发送三行，'
                             '第一行「绑定兑换」，第二行账号，第三行密码。'
                             '更换区服可发送「国服iOS」或「国服安卓」。')
                elif len(parts[1]) > 256 or len(parts[2]) > 256:
                    reply = '账号或密码长度超出支持范围，请检查输入。'
                else:
                    candidate={'account':parts[1].strip(),'password':parts[2],'server':server}
                    if profile:candidate['accountId']=profile['id']
                    parts.clear();event.message_str='';message=''
                    await event.send(MessageChain(chain=[Plain('正在验证游戏登录；验证成功并取得 UID 后才会保存绑定。')]))
                    try:
                        verified=await self._verified_private_binding(member,candidate,event)
                        if verified.get('kind')=='ready':
                            reply='绑定验证成功，角色 UID '+str(verified['friend_uid'])+'。群里 @我 发「兑换」即可。'
                        else:reply=verified.get('message','登录验证未通过，账号密码未保存。')
                    except ValueError as error:reply=str(error)
                    except Exception:reply='登录验证中断，新的账号密码未保存；原来有效的账号和会话仍保留。'
                    finally:candidate.clear()
                parts.clear()
                event.message_str = ''
                message = ''
            elif command == '删除兑换密码':
                reply = '仅管理员可解绑，请联系管理员并提供游戏 UID。'
            else:
                try:
                    stored = self.account_store.load(target)
                    reply = (stored.get('status', '账号密码已加密保存，等待首次登录。')
                             if stored else '尚未保存兑换账号密码。私聊发送「绑定兑换」可查看格式。')
                    if stored and stored.get('server'):
                        label = 'iOS' if stored['server'] == 'ios' else '安卓'
                        reply = '国服 ' + label + '。' + reply
                    if stored:
                        stored.clear()
                except Exception:
                    reply = '本机无法解密绑定，请重新发送「绑定兑换」。'
        await event.send(MessageChain(chain=[Plain(reply)]))

    async def _verified_private_binding(self,owner,value,event):
        from .validated_binding import binding_attempt
        from .api_verification import relay_verification
        import importlib.util
        loop=asyncio.get_running_loop()
        def notify(payload):
            if payload.get('kind')=='verification_required':
                text='官方要求验证码，请打开网页完成后继续本次登录：\n'+payload['url']
                asyncio.run_coroutine_threadsafe(event.send(MessageChain(chain=[Plain(text)])),loop).result(timeout=25)
        def run():
            spec=importlib.util.spec_from_file_location('private_binding_worker',PROJECT/'fgo-cn-apple-worker.py')
            game_worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(game_worker)
            book=AccountBook(PROJECT/'data/astrbot')
            with binding_attempt(book,owner,value) as attempt:
                result=game_worker.refresh_session(attempt.key,store_override=attempt.store,force_password=True,
                    verification_callback=lambda parameters:relay_verification(parameters,notify,180))
                if result.get('kind')=='ready':attempt.commit(result)
                return result
        async with self.tasks.slot('api'):
            return await asyncio.to_thread(run)

    async def terminate(self):
        if hasattr(self,'_online_worker'):
            self._online_worker.cancel()
            await asyncio.gather(self._online_worker,return_exceptions=True)
        if hasattr(self,'_tree_worker'):
            self._tree_worker.cancel()
            await asyncio.gather(self._tree_worker,return_exceptions=True)
        if hasattr(self,'_daily_worker'):self._daily_worker[0].set()
        async with self.bridge_lock:
            await self._stop_bridge()
        for bridge in self.bridges:
            if bridge and bridge.returncode is None:
                bridge.kill()
                await bridge.wait()

    async def _stop_bridge(self):
        if self.bridge and self.bridge.returncode is None:
            self.bridge.kill()
            await self.bridge.wait()
        self.bridge = None

    async def _cn_api_request(self, member, refresh=False, check=False, event=None, quantity='all', statistics=False, statistics_server=None, online_guard=None):
        self._services()
        record = self.account_store.load(member) or {}
        identity = str(record.get('account', member)).strip().casefold()
        account_key = 'game:' + hashlib.sha256(identity.encode()).hexdigest()
        record.clear()
        identity = ''
        async with self.tasks.member(account_key), self.tasks.slot('api'):
            if online_guard is not None and (not check or not refresh or not online_guard()):
                return {'kind':'disabled'}
            if event is not None and not event.is_private_chat():
                if not self.policy.allows(str(event.get_group_id()),classify(event.message_str)):
                    return {'kind':'disabled','message':'本群已关闭此指令，本次未执行。'}
            return await self._cn_api_request_unlimited(member, refresh, check, event, quantity, statistics, statistics_server)

    async def _cn_api_request_unlimited(self, member, refresh=False, check=False, event=None, quantity='all', statistics=False, statistics_server=None):
        arguments = ['--member', member, '--quantity', str(quantity)]
        if refresh:
            arguments.append('--refresh')
        if check:
            arguments.append('--check')
        if statistics:
            arguments.append('--statistics')
        if statistics_server is not None:
            if not statistics or statistics_server not in {'ios', 'android'}:
                raise ValueError('Explicit server is only supported for statistics')
            arguments += ['--statistics-server', statistics_server]
        record=self.account_store.load(member) or {}
        worker_name='fgo-jp-worker.py' if record.get('server')=='jp' else 'fgo-cn-apple-worker.py'
        record.clear()
        process = await asyncio.create_subprocess_exec(
            sys.executable, str(PROJECT / worker_name), *arguments,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            limit=32 * 1024 * 1024,
        )
        try:
            async def collect():
                result = None
                while line := await process.stdout.readline():
                    value = json.loads(line)
                    if value.get('kind') == 'verification_required':
                        if event is not None:
                            await event.send(MessageChain(chain=[Plain(
                                ('官方要求账号二次验证，请在运行机器人的电脑打开以下链接并亲自完成验证（3分钟有效）。' if os.name=='nt' else
                                 '官方要求账号二次验证，请打开以下网页亲自完成验证（3分钟有效）。') +
                                '完成后接口流程自动继续：\n' + value['url']
                            )]))
                        self.account_store.set_status(member, '等待官方账号二次验证，请打开验证页面完成。')
                    else:
                        result = value
                await process.wait()
                if process.returncode or not result:
                    return {'kind': 'result', 'message': ('国服统计程序中断，请稍后重试。' if statistics else
                                                        '国服接口程序中断，结果无法确认。请先核对游戏库存。')}
                return result
            result = await asyncio.wait_for(collect(), timeout=440)
            logger.info(f"FGO direct_api completed: kind={result.get('kind')} "
                        f"elapsed_seconds={result.get('elapsed_seconds')}")
            return result
        except asyncio.TimeoutError:
            return {'kind': 'result', 'message': ('国服统计读取超时，请稍后重试。' if statistics else
                                                '国服接口等待超时，结果无法确认。请先核对库存，暂勿重复提交。')}
        except (ValueError, TypeError):
            return {'kind': 'result', 'message': ('国服统计返回异常，请稍后重试。' if statistics else
                                                '国服接口返回异常，结果无法确认。请先核对游戏库存。')}
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()

    async def _cn_api_exchange(self, member, refresh=False):
        result = await self._cn_api_request(member, refresh=refresh)
        if result.get('kind') in {'no_session', 'session_expired'}:
            return None
        return result.get('message', '国服接口未返回可确认的兑换结果，请先核对游戏库存。')

    async def _request(self, payload: dict) -> dict:
        self._services()
        async with self.tasks.slot('bridge'):
            if payload.get('policy_group') and not self.policy.allows(payload['policy_group'],classify(payload['content'])):
                return {'text':'本群已关闭此指令，本次未执行。'}
            index = await self.bridge_slots.get()
            try:
                return await self._request_bridge(index, payload)
            finally:
                self.bridge_slots.put_nowait(index)

    async def _request_bridge(self, index, payload):
        bridge = self.bridges[index]
        try:
            if not bridge or bridge.returncode is not None:
                env = {
                    key: value
                    for key, value in os.environ.items()
                    if key in {"PATH", "Path", "SYSTEMROOT", "SystemRoot", "WINDIR",
                               "TEMP", "TMP", "FOOD_REFERENCE_KCAL"}
                }
                bridge = await asyncio.create_subprocess_exec(
                    os.environ.get("FOOD_FGO_NODE", "node"),
                    str(PROJECT / "astrbot-bridge.mjs"),
                    cwd=PROJECT,
                    env=env,
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL,
                    limit=65536,
                )
                self.bridges[index] = bridge
            bridge.stdin.write((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
            await bridge.stdin.drain()
            line = await asyncio.wait_for(bridge.stdout.readline(), timeout=15)
            if not line:
                raise RuntimeError("Fixed-command worker disconnected")
            return json.loads(line)
        except (Exception, asyncio.CancelledError):
            if bridge and bridge.returncode is None:
                bridge.kill()
                await bridge.wait()
            self.bridges[index] = None
            raise

    @filter.regex(APPLE_COMMAND, priority=10000)
    async def apple_command(self, event: AstrMessageEvent):
        try:
            await self._apple_command(event)
        except QueueFull as error:
            event.stop_event()
            await event.send(MessageChain(chain=[Plain(str(error))]))

    async def _apple_command(self, event: AstrMessageEvent, tree=False):
        event.stop_event()
        group = os.environ.get("ASTRBOT_TEST_GROUP_OPENID")
        group_id = str(event.get_group_id() or "")
        if event.get_platform_name() != "qq_official" or event.is_private_chat() or not group_id:
            return
        sender = str(event.get_sender_id())
        if not sender or sender == str(event.get_self_id()):
            return
        command,selector = split_profile_command(command_text(event.message_str))
        if tree:command='兑换'
        is_exchange = re.fullmatch(r'兑换(?:\s*[1一]\s*个)?', command) is not None
        quantity = 'all' if command == '兑换' else 1
        additional_groups = os.environ.get("ASTRBOT_ADDITIONAL_GROUP_OPENIDS", "").split(",")
        if not self._group_allowed(event):
            return
        if (is_exchange or command == '兑换状态') and not any(
            isinstance(part, At) and str(part.qq) == str(event.get_self_id())
            for part in event.get_messages()
        ):
            return
        try:profile=self._profile(sender,selector)
        except ValueError as error:
            await event.send(MessageChain(chain=[Plain(str(error))]));return
        target=profile['key']
        root = PROJECT / 'data' / 'astrbot'
        config_path = root / 'fgo-apple-config.json'
        if command == '兑换状态':
            try:
                record = self.account_store.load(target)
                reply = (record.get('status', '账号密码已保存，等待首次登录。')
                         if record else '尚未保存兑换账号密码。请私聊发「绑定兑换」。')
                if record:
                    record.clear()
            except Exception:
                reply = '读取兑换状态失败，请稍后重试。'
            await event.send(MessageChain(chain=[Plain(reply)]))
            return
        if is_exchange:
            label = '全部可兑换数量' if quantity == 'all' else '1 个'
            await event.send(MessageChain(chain=[Plain(f'🌱 {profile["label"]}｜正在查询AP与树苗，兑换{label}。')]))
        request_started = time.monotonic()
        async with self.tasks.member(sender):
            if not self.policy.allows(group_id, classify(command)):
                await event.send(MessageChain(chain=[Plain('本群已关闭此指令，本次未执行。')]))
                return
            try:
                config = json.loads(config_path.read_text(encoding='utf-8'))
                accounts = config.get('accounts', [config])
                account = next((item for item in accounts if item.get('member') == sender), None)
                if '绑定' in command:
                    if account is not None:
                        return
                    code = command.split()[-1]
                    account = next((item for item in accounts if not item.get('member')
                                    and hmac.compare_digest(code, item.get('pairing_code', ''))), None)
                    if account is None:
                        return
                    account['member'] = sender
                    del account['pairing_code']
                    pending = config_path.with_suffix('.tmp')
                    pending.write_text(json.dumps(config), encoding='utf-8')
                    pending.replace(config_path)
                    reply = '蓝苹果兑换已绑定。'
                else:
                    credentials = self.account_store.load(target)
                    if credentials is not None and not (credentials.get('jp') or (credentials.get('account') and credentials.get('password'))):
                        await event.send(MessageChain(chain=[Plain(
                            '区服已经选择，请在私聊发送「绑定兑换」并填写账号密码，完成绑定后再兑换。'
                        )]))
                        credentials.clear()
                        return
                    if credentials is None:
                        await event.send(MessageChain(chain=[Plain(
                            '这个 QQ 尚未绑定接口登录账号。请在私聊发送「绑定兑换」完成账号密码绑定。'
                        )]))
                        return
                    credentials.clear()
                    message_id = event.message_obj.message_id
                    if not message_id:
                        return
                    with closing(sqlite3.connect(root / 'fgo-apple-requests.sqlite')) as db, db:
                        db.execute('CREATE TABLE IF NOT EXISTS requests (message_id TEXT PRIMARY KEY)')
                        added = db.execute('INSERT OR IGNORE INTO requests VALUES (?)', (message_id,)).rowcount
                    if not added:
                        return
                    self.account_store.set_status(target, '正在通过接口处理兑换。')
                    result = await self._cn_api_request(target, event=event, quantity=quantity)
                    from .tree_tasks import exchange_reply
                    reply = exchange_reply(result)
            except QueueFull as error:
                reply = str(error)
            except Exception:
                logger.warning('蓝苹果兑换流程中断，请在游戏内核对状态。')
                reply = '兑换流程中断。请先在游戏里核对结果。'
            if is_exchange:
                elapsed = time.monotonic() - request_started
                reply += f'\n账号：{profile["label"]}；接口耗时 {elapsed:.2f} 秒（含排队及验证）。'
                try:
                    self.account_store.set_status(target, reply)
                except Exception:
                    logger.warning('兑换状态保存失败。')
        await event.send(MessageChain(chain=[Plain(reply)]))

    @filter.regex(CAPTURE_COMMAND, priority=10000)
    async def capture_entry(self, event: AstrMessageEvent):
        event.stop_event()
        if event.get_platform_name() != "qq_official":
            return
        command,selector = split_profile_command(command_text(event.message_str))
        if event.is_private_chat():
            if "账号密码" in command:
                await event.send(MessageChain(chain=[Plain(
                    "抓包会直接使用此 QQ 已绑定的游戏账号，无需重复提供密码。请回群里 @我 发「抓包」。"
                )]))
            return

        allowed_group = os.environ.get("ASTRBOT_TEST_GROUP_OPENID")
        additional_groups = os.environ.get("ASTRBOT_ADDITIONAL_GROUP_OPENIDS", "").split(",")
        group_id = str(event.get_group_id() or "")
        if not group_id or not self._group_allowed(event):
            return
        if not any(isinstance(part, At) and str(part.qq) == str(event.get_self_id()) for part in event.get_messages()):
            return
        if "扫码" in command:
            try:
                async with self.tasks.slot('qr'):
                    if not self.policy.allows(group_id, classify(command)): return
                    await self.capture_qr(event, "android" if "安卓" in command else "ios")
                return
            except QueueFull as error:
                reply = str(error)
        else:
            member = str(event.get_sender_id() or '')
            try:profile=self._profile(member,selector)
            except ValueError as error:
                await event.send(MessageChain(chain=[Plain(str(error))]));return
            target=profile['key']
            binding = self.account_store.load(target) if member else None
            bound = bool(binding and (binding.get('jp') or (binding.get('account') and binding.get('password'))))
            if binding:
                binding.clear()
            if not bound:
                reply = "这个 QQ 尚未绑定游戏账号。请 @我 发「绑定账号」完成首次绑定，之后发「抓包」即可直接出图。也可发「抓包-扫码」临时扫码。"
            else:
                include_materials = bool(re.search(r'[-－—]\s*素材', command))
                bond_quartz = '羁绊圣晶石' in command or bool(re.search(r'[-－—]\s*羁绊',command))
                selection = re.fullmatch(r'(?:FGO\s+)?(?:羁绊圣晶石|抓包(?:\s*[-－—]\s*(?:素材|羁绊|图鉴|强度(?:\s*[5五]星)?|[5五]星(?:细明|明细)|最[欧非]卡池(?:\s*(?:[1-5一二三四五]宝|全期|全部))?))?)\s*(安卓|ios)', command, flags=re.IGNORECASE)
                statistics_server = ('android' if selection[1] == '安卓' else 'ios') if selection else None
                try:
                    async with self.tasks.member(member):
                        if not self.policy.allows(group_id, classify(command)): return
                        if re.search(r'[5五]星(?:细明|明细)', command):
                            await self.capture_bound(event, target, statistics_server=statistics_server, five_detail=True)
                        elif '最欧卡池' in command or '最非卡池' in command:
                            match = re.search(r'([1-5一二三四五])宝', command)
                            minimum = 1 if re.search('全部|全期', command) else 5
                            if match:
                                minimum = '12345一二三四五'.index(match[1]) % 5 + 1
                            await self.capture_bound(event, target, statistics_server=statistics_server, luck=minimum, worst='最非卡池' in command)
                        elif '强度' in command:
                            await self.capture_bound(event,target,statistics_server=statistics_server,strength='five' if re.search(r'强度\s*[5五]星',command) else True)
                        elif '图鉴' in command:
                            await self.capture_bound(event,target,statistics_server=statistics_server,roster=True)
                        elif bond_quartz:
                            await self.capture_bound(event,target,statistics_server=statistics_server,bond_quartz=True)
                        elif include_materials:
                            await self.capture_bound(event, target, statistics_server=statistics_server, include_materials=True)
                        elif statistics_server:
                            await self.capture_bound(event, target, statistics_server=statistics_server)
                        else:
                            await self.capture_bound(event, target)
                except QueueFull as error:
                    await event.send(MessageChain(chain=[Plain(str(error))]))
                return
        await event.send(MessageChain(chain=[Plain(reply)]))

    async def capture_bound(self, event, member, statistics_server=None, include_materials=False, bond_quartz=False, roster=False, strength=False, luck=0, worst=False, five_detail=False):
        import base64
        started = time.monotonic()
        label = ('国服安卓' if statistics_server == 'android' else '国服iOS') if statistics_server else '绑定区服'
        await event.send(MessageChain(chain=[Plain(f'已读取此 QQ 的绑定，正在获取{label}统计数据。')]))
        result = await self._cn_api_request(member, event=event, statistics=True, statistics_server=statistics_server)
        if result.get('kind') != 'statistics':
            message = result.get('message', '统计读取未完成，请稍后重试。').replace('本次未兑换。', '本次未生成统计图。')
            await event.send(MessageChain(chain=[Plain(message)]))
            return
        body = base64.b64decode(result.pop('data'), validate=True)
        server = result['server']
        if statistics_server is not None and server != statistics_server:
            await event.send(MessageChain(chain=[Plain('统计返回的区服与指令不符，已停止出图。')]))
            return
        if five_detail:
            async with self.tasks.slot('render'):
                await self._render_bound(event, body, server, started, five_detail=True)
            return
        if luck:
            async with self.tasks.slot('render'):
                await self._render_bound(event, body, server, started, luck=luck,worst=worst)
            return
        await event.send(MessageChain(chain=[Plain('统计数据已取得，正在生成完整长图。')]))
        async with self.tasks.slot('render'):
            if strength:
                await self._render_bound(event,body,server,started,strength=strength)
            elif roster:
                await self._render_bound(event,body,server,started,roster=True)
            elif bond_quartz:
                await self._render_bound(event,body,server,started,bond_quartz=True)
            elif include_materials:
                await self._render_bound(event, body, server, started, include_materials=True)
            else:
                await self._render_bound(event, body, server, started)

    async def _render_bound(self, event, body, server, started, include_materials=False, bond_quartz=False, roster=False, strength=False, luck=0, worst=False, five_detail=False):
        executable = stat_python()
        process = None
        try:
            arguments = [executable, str(PROJECT / 'fgo-capture-worker.py'), server, '--stdin']
            if include_materials: arguments.append('--materials')
            if five_detail: arguments.append('--five-detail')
            if luck:
                arguments.extend(['--luck', str(luck)])
                if worst: arguments.append('--worst')
            if strength: arguments.append('--strength-five' if strength=='five' else '--strength')
            if roster: arguments.append('--roster')
            if bond_quartz: arguments.append('--bond-quartz')
            process = await asyncio.create_subprocess_exec(
                *arguments,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL, limit=32 * 1024 * 1024,
            )
            output, _ = await asyncio.wait_for(process.communicate(body), timeout=140)
            body = b''
            rows = [json.loads(line) for line in output.splitlines() if line]
            issue=next((row for row in rows if row.get('kind')=='report_error'),None)
            if issue:
                await event.send(MessageChain(chain=[Plain(issue['data'])]));return
            reports = [row for row in rows if row.get('kind') == 'report']
            if process.returncode or not reports:
                raise ValueError('Statistics image unavailable')
            for report in reports:
                await event.send(MessageChain(chain=[Image.fromBase64(report['data'])]))
            logger.info(f'Bound FGO statistics image sent: elapsed_seconds={time.monotonic()-started:.3f}')
        except (OSError, ValueError, TimeoutError):
            await event.send(MessageChain(chain=[Plain('统计数据已取得，但长图生成未完成，请稍后重试。')]))
        finally:
            body = b''
            if process is not None and process.returncode is None:
                process.kill()
                await process.wait()

    @filter.regex(r"^/?兑换联调\s*$", priority=10000)
    async def apple_private_probe(self, event: AstrMessageEvent):
        event.stop_event()
        if event.get_platform_name() == "qq_official" and event.is_private_chat():
            await event.send(MessageChain(chain=[Plain(
                "兑换私聊联调消息已收到。请勿在这里发送账号密码。"
            )]))

    async def capture_qr(self, event: AstrMessageEvent, server: str):
        executable = Path(stat_python())
        try:
            process = await asyncio.create_subprocess_exec(
                str(executable), str(PROJECT / 'fgo-capture-worker.py'), server,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                limit=24 * 1024 * 1024,
            )
        except OSError:
            await event.send(MessageChain(chain=[Plain('本机统计工具无法启动。')]))
            return
        try:
            timeout = 45
            while True:
                line = await asyncio.wait_for(process.stdout.readline(), timeout)
                result = json.loads(line)
                kind = result['kind']
                if kind == 'scanned':
                    await event.send(MessageChain(chain=[Plain('扫码成功，请在手机上确认授权。')]))
                    continue
                if kind == 'authorized':
                    timeout = 120
                    await event.send(MessageChain(chain=[Plain('授权成功，正在生成统计图。')]))
                    continue
                if kind in {'qr', 'report'}:
                    await event.send(MessageChain(chain=[Image.fromBase64(result['data'])]))
                    if kind == 'report':
                        return
                    timeout = 230
                else:
                    message = ('本机抓包工具缺少应用登录配置 game-protocol.json。'
                               if kind == 'configuration_missing' else
                               '扫码会话已过期或授权未成功，请重新发码并在手机上确认。' if kind == 'scan_failed' else
                               '本次扫码或统计出图失败，请重新发起。')
                    await event.send(MessageChain(chain=[Plain(message)]))
                    return
        except (TimeoutError, ValueError):
            await event.send(MessageChain(chain=[Plain('本次扫码或统计出图未完成，请重新发起。')]))
        finally:
            if process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
            await process.wait()

    @filter.regex(FIXED_COMMAND, priority=10000)
    async def fixed_command(self, event: AstrMessageEvent):
        platform = event.get_platform_name()
        if platform != "webchat":
            setting = GROUP_SETTINGS.get(platform)
            allowed_groups = {os.environ[setting]} if setting and os.environ.get(setting) else set()
            if platform == "qq_official":
                if self._group_allowed(event): allowed_groups.add(str(event.get_group_id()))
            if (event.is_private_chat() or str(event.get_group_id()) not in allowed_groups
                    or str(event.get_sender_id()) == str(event.get_self_id())):
                event.stop_event()
                return

        content = command_text(event.message_str)
        local_command = content.lower().rstrip("？?。！!")
        needs_food_chat = (
            local_command not in {"help", "帮助", "今天吃了多少"}
            and not local_command.startswith("fgo")
            and not local_command.startswith("我今天吃了")
            and not local_command.startswith("我想吃")
        )
        if needs_food_chat:
            # Keep the recommendation and recipe in AstrBot's normal LLM history.
            event.is_at_or_wake_command = True
            event.message_str = content
            return

        event.stop_event()
        event.is_at_or_wake_command = False

        payload = {
            "group": food_origin(event),
            "member": str(event.get_sender_id()),
            "id": str(event.message_obj.message_id or uuid4()),
            "content": content,
        }
        if platform == 'qq_official': payload['policy_group'] = str(event.get_group_id())
        try:
            response = await self._request(payload)
            if response.get("help") and HELP_CARD.is_file():
                chain = [Image.fromFileSystem(str(HELP_CARD))]
            else:
                chain = [Plain(response["text"])]
                if image := response.get("image"):
                    chain.append(Image.fromFileSystem(image))
        except Exception:
            logger.warning("小馆固定指令处理失败")
            chain = [Plain("指令暂时无法处理，请稍后再试。")]
        await event.send(MessageChain(chain=chain))
