"""微光的资源占用：实测数据 + 三道自我保护。

用户问「轮询会不会把 2 核 2G 的服务器跑死」。实测结论：

  · 一轮 tick（30 秒一次）在 20 个会话下约 7ms、零 token —— **轮询本身可忽略**
  · 每条群消息的存储开销约 1ms
  · 真正重的是**记忆抽取**：一次把最多 200 条消息渲染成提示词
    （实测约 1 万字符 / 8 千多 token），且发生在消息处理路径里、要等模型返回

而 AstrBot 的 EventBus 给每个事件起独立任务、**没有并发上限**，
所以「模型慢 + 消息密」时任务会堆积。因此加了三道保护：

  1. 同一群不并发抽取（并发去重放在 extract 里，覆盖面板/指令等所有入口）
  2. extract_min_interval：两次抽取之间的最短间隔
  3. extract_max_messages：单次抽取读取的消息条数上限（直接决定提示词大小）
"""

from __future__ import annotations

import asyncio

from proactive.config import Config
from proactive.context import ContextBuilder
from proactive.memory import MemoryManager
from proactive.store import Store

UMO = "aiocqhttp:GroupMessage:1001"
SAMPLE = "今天中午吃什么好呢 我想吃面 你们呢 要不一起点外卖吧 我请客"


class RecLLM:
    """记录每次送进模型的 prompt 长度，并可模拟慢模型。"""

    def __init__(self, delay: float = 0.0):
        self.calls: list[int] = []
        self.delay = delay
        self.last_error = ""

    async def chat(self, prompt="", system_prompt="", umo=None, temperature=None):
        self.calls.append(len(prompt))
        if self.delay:
            await asyncio.sleep(self.delay)
        return "[]"


def build(store, **memory_over):
    cfg = Config({"memory": memory_over} if memory_over else {})
    llm = RecLLM()
    mem = MemoryManager(cfg, store, llm, ContextBuilder(cfg, store), None)
    return cfg, mem, llm


async def fill(store, n: int = 200):
    await store.ensure_session(UMO, "group", "1001", enabled=True)
    for i in range(n):
        await store.add_message(UMO, "user", f"{SAMPLE}（第{i}条）",
                                sender_id="999", sender_name="群友")


def run(coro):
    return asyncio.run(coro)


# ======================================================================
#  默认值
# ======================================================================
def test_extract_defaults_are_bounded(cfg):
    c = cfg({})
    assert c.extract_every == 30
    assert c.extract_min_interval == 120, "默认应限制抽取频率，否则密集消息会连续触发长调用"
    assert c.extract_max_messages == 200
    # 越界要夹住
    assert cfg({"memory": {"extract_min_interval": -5}}).extract_min_interval == 0
    assert cfg({"memory": {"extract_min_interval": 999999}}).extract_min_interval == 86400
    assert cfg({"memory": {"extract_max_messages": 99999}}).extract_max_messages == 500
    assert cfg({"memory": {"extract_max_messages": 1}}).extract_max_messages == 5


# ======================================================================
#  保护一：同一群不并发抽取
# ======================================================================
def test_concurrent_extract_is_deduplicated(store):
    """并发触发只能产生一次模型调用（否则小内存机器会被叠加的长调用拖垮）。"""
    async def scenario():
        await fill(store)
        cfg, mem, llm = build(store, extract_min_interval=0)
        mem.llm.delay = 0.3       # 模拟慢模型，制造重叠窗口
        await asyncio.gather(*[mem.extract(UMO) for _ in range(5)])
        return len(llm.calls)

    assert run(scenario()) == 1


def test_concurrent_maybe_extract_is_deduplicated(store):
    async def scenario():
        await fill(store)
        cfg, mem, llm = build(store, extract_min_interval=0)
        mem.llm.delay = 0.3
        await asyncio.gather(*[mem.maybe_extract(UMO) for _ in range(5)])
        return len(llm.calls)

    assert run(scenario()) == 1


# ======================================================================
#  保护二：最短间隔
# ======================================================================
def test_min_interval_blocks_repeat(store):
    async def scenario():
        await fill(store)
        cfg, mem, llm = build(store, extract_min_interval=600, extract_every=10)
        await mem.maybe_extract(UMO)
        first = len(llm.calls)
        await fill(store, 60)              # 再攒够条数
        await mem.maybe_extract(UMO)       # 但间隔没到
        blocked = len(llm.calls)
        await store.update_session(UMO, last_extract_ts=0)   # 模拟间隔已过
        await mem.maybe_extract(UMO)
        after = len(llm.calls)
        return first, blocked, after

    first, blocked, after = run(scenario())
    assert first == 1, f"首次应抽取: {first}"
    assert blocked == first, f"间隔内不该重复抽取: {blocked}"
    assert after > blocked, f"间隔过后应能再抽取: {after}"


# ======================================================================
#  保护三：提示词大小随上限收敛
# ======================================================================
def test_max_messages_shrinks_prompt(store):
    async def measure(limit: int) -> int:
        await fill(store, 260)
        cfg, mem, llm = build(store, extract_max_messages=limit,
                              extract_min_interval=0, extract_every=1)
        await store.update_session(UMO, last_extract_ts=0)
        await mem.extract(UMO)
        return llm.calls[0] if llm.calls else 0

    # 同一个 store 复用，先清一下消息，避免相互影响
    sizes = {}
    for limit in (200, 50):
        run(store.clear_messages(UMO))
        sizes[limit] = run(measure(limit))

    assert sizes[200] > 0 and sizes[50] > 0, sizes
    assert sizes[50] < sizes[200] * 0.6, (
        f"上限没起作用: 200->{sizes[200]} 字符, 50->{sizes[50]} 字符"
    )


def test_extract_disabled_is_free(store):
    """关掉记忆抽取后，消息路径上不再有任何模型调用。"""
    async def scenario():
        await fill(store)
        cfg, mem, llm = build(store, enable=False)
        await mem.maybe_extract(UMO)
        return len(llm.calls)

    assert run(scenario()) == 0


# ======================================================================
#  保护四：SQLite 等锁超时（治 "database is locked"）
# ======================================================================
def test_store_waits_for_write_lock(store):
    """必须显式设置等锁超时。

    ``sqlite3.connect`` 默认只等 5 秒。本插件的库与 AstrBot 核心的库在同一进程
    同一块磁盘上，写锁全局互斥；别人持锁超过 5 秒时，默认连接直接抛
    ``sqlite3.OperationalError: database is locked``。
    用户线上日志里核心自己就在报这个错——正是这类争抢。

    实测：另一写者持锁 7 秒时，默认 5 秒超时必失败，设为 30 秒则正常通过。
    """
    assert Store.LOCK_TIMEOUT_SECONDS >= 30, "等锁超时不该低于 AstrBot 核心的 30 秒"
    busy = store._conn.execute("PRAGMA busy_timeout").fetchone()[0]
    assert busy >= 30000, f"busy_timeout 未设置: {busy} ms"
    assert store._conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"


def test_store_survives_concurrent_writer(tmp_path):
    """另一个连接持写锁数秒时，本插件的写入应当排队等待而不是报错。"""
    import sqlite3
    import threading
    import time

    db_dir = str(tmp_path / "lock")
    st = Store(db_dir)
    db_path = st.path

    ready = threading.Event()
    hold = 6.0

    def holder():
        conn = sqlite3.connect(db_path, timeout=30)
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("INSERT INTO messages (umo, role, content, ts) "
                     "VALUES ('x', 'user', 'holder', 0)")
        ready.set()
        time.sleep(hold)
        conn.commit()
        conn.close()

    th = threading.Thread(target=holder, daemon=True)
    th.start()
    assert ready.wait(5), "持锁线程没起来"

    before = run(st.count_messages(UMO))
    t0 = time.time()
    # 走真实写入路径；若等锁超时设置失效，这里会抛 OperationalError
    run(st.add_message(UMO, "user", "等锁测试", sender_id="1"))
    waited = time.time() - t0

    assert waited > 1.0, f"没有真的等待持锁者（只用了 {waited:.1f}s），测试无意义"
    after = run(st.count_messages(UMO))
    assert after == before + 1, f"写入没落库: {before} -> {after}"
    th.join(timeout=15)
    st.close()


# ======================================================================
#  保护五：发送失败不再无限重试（退群后的重试风暴）
# ======================================================================
def test_send_failure_stops_retrying(tmp_path, monkeypatch):
    """群已退出/解散时，不能每 30 秒重试一次直到永远。

    用户反馈：「已经退出的群，微光还在一直重试」。

    根因：``fire()`` 发送失败时**不写** ``last_proactive_ts``，
    于是冷却时间恒为 0，每个 tick 都会再试一次。
    现在改为连续失败 ``max_send_failures`` 次后自动暂停该会话。
    """
    # 这两项测试需要触发实际发送，夜间运行也应处于允许发言的时段。
    from timekit import freeze_now
    freeze_now(monkeypatch)
    from proactive.scheduler import Scheduler
    from proactive.textutil import now_ts

    class Gen:
        async def generate(self, *a, **k):
            return {"ok": True, "content": "在吗", "error": "",
                    "reason": "", "trigger": ""}

    async def scenario():
        db = Store(str(tmp_path / "retry"))
        tries = []

        async def sender(umo, text):
            tries.append(umo)
            return False           # 永远发不出去 == 已经退群

        cfg = Config({
            "basic": {"enabled": True, "group_whitelist": ["all"]},
            "guard": {"cooldown_minutes": 0, "max_per_day": 50,
                      "min_human_gap_minutes": 0, "max_send_failures": 3},
            "trigger": {"idle_enable": True, "idle_minutes": 1,
                        "random_enable": False, "schedule_enable": False,
                        "followup_enable": False},
        })
        sch = Scheduler(cfg, db, None, Gen(), sender, None)
        await db.ensure_session(UMO, "group", "999999", enabled=True)
        await db.update_session(UMO, last_human_ts=now_ts() - 7200,
                                last_proactive_ts=0)

        per_tick = []
        for _ in range(7):
            before = len(tries)
            await sch.tick()
            per_tick.append(len(tries) - before)

        session = await db.get_session(UMO) or {}
        db.close()
        return per_tick, session

    per_tick, session = run(scenario())

    assert sum(per_tick[:3]) == 3, f"前 3 轮各该尝试一次: {per_tick}"
    assert int(session.get("paused") or 0) == 1, (
        f"达到上限后应自动暂停: paused={session.get('paused')}"
    )
    assert "发送失败" in str(session.get("paused_reason") or ""), (
        f"暂停原因要写清楚: {session.get('paused_reason')}"
    )
    assert sum(per_tick[3:]) == 0, (
        f"暂停后不该再重试（否则就是用户看到的无限重试）: {per_tick[3:]}"
    )
    assert session.get("last_send_error"), "应记录最后一次失败原因"


def test_success_resets_failure_counter(tmp_path, monkeypatch):
    """发送成功一次就该把失败计数清零，避免误停正常群。"""
    # 这两项测试需要触发实际发送，夜间运行也应处于允许发言的时段。
    from timekit import freeze_now
    freeze_now(monkeypatch)
    from proactive.scheduler import Scheduler
    from proactive.textutil import now_ts

    class Gen:
        async def generate(self, *a, **k):
            return {"ok": True, "content": "在吗", "error": "",
                    "reason": "", "trigger": ""}

    async def scenario():
        db = Store(str(tmp_path / "reset"))
        ok = {"v": False}

        async def sender(umo, text):
            return ok["v"]

        cfg = Config({
            "basic": {"enabled": True, "group_whitelist": ["all"]},
            "guard": {"cooldown_minutes": 0, "max_per_day": 50,
                      "min_human_gap_minutes": 0, "max_send_failures": 3},
            "trigger": {"idle_enable": True, "idle_minutes": 1,
                        "random_enable": False, "schedule_enable": False,
                        "followup_enable": False},
        })
        sch = Scheduler(cfg, db, None, Gen(), sender, None)
        await db.ensure_session(UMO, "group", "999999", enabled=True)
        await db.update_session(UMO, last_human_ts=now_ts() - 7200,
                                last_proactive_ts=0)

        await sch.tick()                      # 失败 1 次
        await sch.tick()                      # 失败 2 次
        mid = await db.get_session(UMO) or {}
        assert int(mid.get("send_failures") or 0) == 2, mid

        ok["v"] = True                        # 恢复可发送
        await db.update_session(UMO, last_proactive_ts=0, cooldown_ok=1)
        # 冷却为 0，直接再跑一轮
        await sch.tick()
        after = await db.get_session(UMO) or {}
        db.close()
        return mid, after

    mid, after = run(scenario())
    assert int(mid.get("send_failures") or 0) == 2, mid
    assert int(after.get("send_failures") or 0) == 0, (
        f"发送成功后计数应清零: {after.get('send_failures')}"
    )
    assert int(after.get("paused") or 0) == 0, "正常群不该被暂停"
