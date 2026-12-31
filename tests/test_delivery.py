"""微光。使用模拟生成器与发送器，统计用例使用临时 SQLite 数据库。"""
import asyncio
import datetime
import tempfile
import time
import unittest
from unittest.mock import AsyncMock

from proactive.config import Config
from proactive.scheduler import Scheduler
from proactive.store import Store


class SchedulerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Store(folder.name)
        self.addCleanup(self.db.close)
        self.umo = "qq:GroupMessage:123"

    async def test_07_same_group_daily_limit(self):
        cfg = Config({
            "basic": {"enabled": True, "group_whitelist": ["all"]},
            "guard": {"max_per_day": 1, "quiet_start": "23:30", "quiet_end": "08:00"},
            "trigger": {"idle_enable": True, "idle_minutes": 10,
                        "instant_enable": True, "instant_probability": 100},
            "advanced": {"dry_run": False},
        })
        started, release = asyncio.Event(), asyncio.Event()
        gen, send = AsyncMock(), AsyncMock(return_value=True)

        async def generate(session, trigger, *args, **kwargs):
            if trigger == "idle":
                started.set()
                await release.wait()
            return {"ok": True, "content": trigger}

        gen.generate.side_effect = generate
        s = Scheduler(cfg, self.db, None, gen, send)
        await self.db.ensure_session(self.umo, "group", "123", enabled=True)
        await self.db.update_session(self.umo, last_human_ts=time.time() - 43200)
        noon = datetime.datetime.now().replace(hour=12, minute=0)
        idle = asyncio.create_task(s._process(await self.db.get_session(self.umo), noon))
        try:
            await asyncio.wait_for(started.wait(), 2)
            await self.db.update_session(self.umo, last_human_ts=time.time())
            instant = asyncio.create_task(s.try_instant(await self.db.get_session(self.umo), noon))
            await asyncio.wait([instant], timeout=0.5)
        finally:
            release.set()
        await asyncio.wait_for(asyncio.gather(idle, instant), 5)
        self.assertEqual(send.await_count, 1, "上限是 1，两个触发器只能发出一条")

    async def test_08_daytime_quiet(self):
        for start, end in [("12:00", "13:00"), ("00:00", "08:00")]:
            with self.subTest(start=start, end=end):
                cfg = Config({"guard": {"quiet_start": start, "quiet_end": end},
                              "trigger": {"random_min_per_day": 2, "random_max_per_day": 2}})
                sch = Scheduler(cfg, self.db, None, None, None)
                plan = sch.random_targets(self.umo, datetime.datetime(2026, 3, 1, 12, 0))
                self.assertEqual(len(plan), 2)
                for stamp in plan:
                    hhmm = datetime.datetime.fromtimestamp(stamp).strftime("%H:%M")
                    self.assertFalse(start <= hhmm < end)

    async def test_14_reply_only_for_sent(self):
        now = time.time()
        await self.db.add_history(self.umo, "idle", "成功", "a", sent=True, ts=now-2)
        await self.db.add_history(self.umo, "random", "失败", "b", sent=False, ts=now-1)
        await self.db.mark_latest_replied(self.umo)
        self.assertEqual((await self.db.overview())["answer_rate"], 1.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
