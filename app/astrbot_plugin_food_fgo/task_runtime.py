"""Bounded asynchronous admission; no network work runs on the event loop."""
import asyncio
from contextlib import asynccontextmanager
import time
from collections import deque

class QueueFull(RuntimeError): pass

class TaskRuntime:
    def __init__(self, policy, max_waiting=None):
        self.policy = policy
        self.max_waiting = max_waiting
        self.running = dict.fromkeys(('api','render','bridge','qr'),0)
        self.waiting = dict.fromkeys(self.running,0)
        self.pending = {kind:deque() for kind in self.running}
        self.members = {}
        self.admitted = set()
        for kind in self.running: self.publish(kind)

    def publish(self,kind):
        self.policy.metric(kind,self.running[kind],self.waiting[kind])

    @asynccontextmanager
    async def admission(self):
        task = asyncio.current_task()
        if task in self.admitted:
            yield
            return
        if len(self.admitted) >= self.policy.limits()['capacity']:
            raise QueueFull('机器人任务名额已满，请稍后重试。')
        self.admitted.add(task)
        try:
            yield
        finally:
            self.admitted.remove(task)

    @asynccontextmanager
    async def slot(self,kind):
        async with self.admission(), self._slot(kind):
            yield

    @asynccontextmanager
    async def _slot(self,kind):
        if self.max_waiting is not None and sum(self.waiting.values()) >= self.max_waiting: raise QueueFull('任务队列已满，请稍后重试。')
        self.waiting[kind] += 1
        token = object()
        self.pending[kind].append(token)
        self.publish(kind)
        acquired = False
        started = time.monotonic()
        try:
            while self.pending[kind][0] is not token or self.running[kind] >= self.policy.limits()[kind]:
                if time.monotonic()-started > 480: raise QueueFull('排队超时，请稍后重试。')
                await asyncio.sleep(0.15)
            self.waiting[kind] -= 1
            self.pending[kind].popleft()
            self.running[kind] += 1
            acquired = True
            self.publish(kind)
            yield
        finally:
            if acquired: self.running[kind] -= 1
            else:
                self.waiting[kind] -= 1
                self.pending[kind].remove(token)
            self.publish(kind)

    @asynccontextmanager
    async def member(self,member):
        async with self.admission(), self._member(member):
            yield

    @asynccontextmanager
    async def _member(self,member):
        entry = self.members.setdefault(member,[asyncio.Lock(),0])
        entry[1] += 1
        acquired = False
        try:
            try:
                await asyncio.wait_for(entry[0].acquire(),timeout=600)
            except TimeoutError:
                raise QueueFull('账号任务排队超时，请稍后重试。') from None
            acquired = True
            yield
        finally:
            if acquired: entry[0].release()
            entry[1] -= 1
            if not entry[1]: self.members.pop(member,None)
