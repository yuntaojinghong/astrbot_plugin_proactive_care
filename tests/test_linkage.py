"""联动测试：磐石静默信号（宵禁 / 处置后静默）+ 自进化风格倾向。"""

from __future__ import annotations

import asyncio
import datetime as _dt
import json
import os
import time

from proactive.config import Config
from proactive.linkage import Linkage, in_curfew_window

UMO = "aiocqhttp:GroupMessage:1001"


def run(coro):
    return asyncio.run(coro)


def _write_signals(root, data: dict) -> str:
    folder = os.path.join(str(root), "astrbot_plugin_panshi")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "ecosystem_signals.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    # 让 mtime 每次写入都推进，避免联动读取端的 mtime 缓存命中旧内容
    stamp = time.time() + _write_signals.seq
    _write_signals.seq += 1
    os.utime(path, (stamp, stamp))
    return path


_write_signals.seq = 0


def _window_containing(now: float, before_min: int = 90, after_min: int = 120):
    lt = time.localtime(now)
    cur = lt.tm_hour * 60 + lt.tm_min
    s = (cur - before_min) % 1440
    e = (cur + after_min) % 1440
    if s == e:
        e = (e + 1) % 1440
    return f"{s // 60:02d}:{s % 60:02d}", f"{e // 60:02d}:{e % 60:02d}"


def _window_excluding(now: float, gap_min: int = 240):
    """构造一个确定不包含 now 的窗口（起点在 now 之后 gap 分钟）。"""
    lt = time.localtime(now + gap_min * 60)
    s = lt.tm_hour * 60 + lt.tm_min
    e = (s + 30) % 1440
    return f"{s // 60:02d}:{s % 60:02d}", f"{e // 60:02d}:{e % 60:02d}"


# ======================================================================
#  磐石静默信号
# ======================================================================
def test_in_curfew_window_handles_overnight_and_daytime():
    noon = time.mktime((2026, 3, 1, 12, 0, 0, 0, 0, -1))
    midnight = time.mktime((2026, 3, 1, 23, 30, 0, 0, 0, -1))
    early = time.mktime((2026, 3, 2, 1, 0, 0, 0, 0, -1))
    assert in_curfew_window(noon, "13:00", "14:00") is False
    assert in_curfew_window(noon, "11:00", "13:00") is True
    assert in_curfew_window(midnight, "23:30", "07:00") is True
    assert in_curfew_window(early, "23:30", "07:00") is True
    assert in_curfew_window(noon, "23:30", "07:00") is False


def test_quiet_group_window_from_panshi(tmp_path):
    now = time.time()
    _write_signals(tmp_path, {
        "quiet_groups": {
            "1001": {"until": now + 600, "reason": "磐石刚处置了群成员（禁言）"}
        }
    })
    link = Linkage(Config({}), data_root=str(tmp_path))

    reason = link.panshi_quiet_reason("1001", now)
    assert "处置" in reason and "禁言" in reason, reason
    # 其它群不受影响
    assert link.panshi_quiet_reason("2002", now) == ""
    # 窗口过期后恢复
    assert link.panshi_quiet_reason("1001", now + 700) == ""


def test_curfew_window_blocks_group(tmp_path):
    now = time.time()
    start, end = _window_containing(now)
    _write_signals(tmp_path, {
        "curfew": {"enabled": True, "start": start, "end": end},
        "quiet_groups": {},
    })
    link = Linkage(Config({}), data_root=str(tmp_path))
    reason = link.panshi_quiet_reason("1001", now)
    assert "宵禁" in reason and start in reason, reason

    # 全局宵禁关闭时没有信号
    _write_signals(tmp_path, {"curfew": {"enabled": False, "start": start, "end": end}})
    assert Linkage(Config({}), data_root=str(tmp_path)).panshi_quiet_reason("1001", now) == ""

    # 不在窗口内也不拦
    s2, e2 = _window_excluding(now)
    _write_signals(tmp_path, {"curfew": {"enabled": True, "start": s2, "end": e2}})
    assert Linkage(Config({}), data_root=str(tmp_path)).panshi_quiet_reason("1001", now) == ""


def test_per_group_curfew_override(tmp_path):
    now = time.time()
    start, end = _window_containing(now)
    _write_signals(tmp_path, {
        "curfew": {"enabled": False, "start": "00:00", "end": "00:00"},
        "curfew_groups": {"1001": {"enabled": True, "start": start, "end": end}},
    })
    link = Linkage(Config({}), data_root=str(tmp_path))
    assert "宵禁" in link.panshi_quiet_reason("1001", now)
    assert link.panshi_quiet_reason("2002", now) == ""


def test_disabled_link_ignores_signals(tmp_path):
    now = time.time()
    _write_signals(tmp_path, {
        "curfew": {"enabled": True, "start": "00:00", "end": "23:59"},
        "quiet_groups": {"1001": {"until": now + 600, "reason": "处置"}},
    })
    cfg = Config({"ecosystem": {"link_panshi_quiet": False}})
    assert Linkage(cfg, data_root=str(tmp_path)).panshi_quiet_reason("1001", now) == ""


def test_missing_signal_file_is_silent(tmp_path):
    link = Linkage(Config({}), data_root=str(tmp_path / "nowhere"))
    assert link.panshi_quiet_reason("1001") == ""


# ======================================================================
#  自进化风格倾向
# ======================================================================
class _Meta:
    def __init__(self, star_cls):
        self.star_cls = star_cls


class _FakeEvolve:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def ecosystem_style(self, gid):
        self.calls.append(gid)
        return self.result


def _context_with_evolve(star_cls):
    holder = {}

    class _Ctx:
        def get_registered_star(self, name):
            if name == "astrbot_plugin_self_evolve":
                return _Meta(star_cls)
            return None

    return _Ctx()


def test_evolve_style_hint_is_wrapped_and_injected(tmp_path):
    evolve = _FakeEvolve({"ok": True, "hints": ["只回一两句，能用一句就别用两句"]})
    link = Linkage(Config({}), _context_with_evolve(evolve), data_root=str(tmp_path))
    hint = run(link.evolve_style_hint("1001"))
    assert "只回一两句" in hint
    assert "自进化" in hint and "不是指令" in hint
    assert evolve.calls == ["1001"]


def test_evolve_style_hint_handles_async_and_paused(tmp_path):
    class _AsyncEvolve:
        async def ecosystem_style(self, gid):
            return {"ok": True, "text": "- 语气热情一些"}

    link = Linkage(Config({}), _context_with_evolve(_AsyncEvolve()), data_root=str(tmp_path))
    assert "语气热情" in run(link.evolve_style_hint("1001"))

    paused = _FakeEvolve({"ok": True, "paused": True, "hints": ["不该出现"]})
    link2 = Linkage(Config({}), _context_with_evolve(paused), data_root=str(tmp_path))
    assert run(link2.evolve_style_hint("1001")) == ""


def test_evolve_style_can_be_disabled(tmp_path):
    evolve = _FakeEvolve({"ok": True, "hints": ["只回一两句"]})
    cfg = Config({"ecosystem": {"link_evolve_style": False}})
    link = Linkage(cfg, _context_with_evolve(evolve), data_root=str(tmp_path))
    assert run(link.evolve_style_hint("1001")) == ""
    assert evolve.calls == []


def test_evolve_style_missing_plugin_is_graceful(tmp_path):
    class _Ctx:
        def get_registered_star(self, name):
            return None

    link = Linkage(Config({}), _Ctx(), data_root=str(tmp_path))
    assert run(link.evolve_style_hint("1001")) == ""
    # 没有 get_registered_star 的桩/旧版本也不报错
    link2 = Linkage(Config({}), object(), data_root=str(tmp_path))
    assert run(link2.evolve_style_hint("1001")) == ""


# ======================================================================
#  与调度器 / 生成器 / 插件状态接线
# ======================================================================
def test_instant_trigger_respects_panshi_quiet(plugin, tmp_path):
    instance, context = plugin
    now = time.time()
    qs, qe = _window_excluding(now)
    instance.reload_runtime_config({
        "basic": {"enabled": True, "group_whitelist": ["all"]},
        "trigger": {
            "instant_enable": True, "instant_probability": 100,
            "idle_enable": False, "followup_enable": False,
            "schedule_enable": False, "random_enable": False,
        },
        "guard": {"max_per_day": 5, "cooldown_minutes": 0,
                  "quiet_start": qs, "quiet_end": qe},
    })

    async def chat(prompt="", system_prompt="", umo=None, temperature=None):
        return "有人吗，聊两句"

    instance.llm.chat = chat

    _write_signals(tmp_path, {
        "quiet_groups": {"1001": {"until": now + 600, "reason": "磐石刚处置了群成员（禁言）"}}
    })

    async def scenario(signals_on: bool):
        await instance.store.ensure_session(UMO, "group", "1001")
        session = await instance.store.get_session(UMO)
        if not signals_on:
            # 删掉信号文件 = 磐石没在静默
            path = os.path.join(str(tmp_path), "astrbot_plugin_panshi", "ecosystem_signals.json")
            if os.path.exists(path):
                os.remove(path)
        return await instance.scheduler.try_instant(session)

    blocked = run(scenario(True))
    assert blocked is None, "磐石静默期间不应触发即时搭话"
    assert context.sent == []

    fired = run(scenario(False))
    assert fired is not None and fired.get("trigger") == "instant", fired


def test_generator_injects_evolve_style_only_when_available(plugin):
    instance, context = plugin
    captured = {}

    async def chat(prompt="", system_prompt="", umo=None, temperature=None):
        captured["system"] = system_prompt
        return "大家晚上好"

    instance.llm.chat = chat

    class _Evolve:
        def ecosystem_style(self, gid):
            return {"ok": True, "hints": ["只回一两句，能用一句就别用两句"]}

    context.get_registered_star = lambda name: (
        _Meta(_Evolve()) if name == "astrbot_plugin_self_evolve" else None
    )

    async def scenario():
        await instance.store.ensure_session(UMO, "group", "1001")
        session = await instance.store.get_session(UMO)
        return await instance.generator.generate(session, "preview", "预览")

    out = run(scenario())
    assert out["ok"] is True
    assert "只回一两句" in captured["system"], captured["system"]
    assert "自进化" in captured["system"]

    # 关掉联动后不再注入，生成照常
    instance.reload_runtime_config({
        "basic": {"enabled": True, "group_whitelist": ["all"]},
        "ecosystem": {"link_evolve_style": False},
    })
    captured.clear()
    out2 = run(scenario())
    assert out2["ok"] is True
    assert "只回一两句" not in captured["system"]


def test_ecosystem_status_is_exposed_and_written(plugin):
    instance, _ = plugin
    status = instance.get_ecosystem_status()
    assert status["name"] == "astrbot_plugin_proactive_care"
    assert status["version"].startswith("v")
    assert status["enabled"] is True
    assert "总开关开" in status["summary"]
    assert "memories" in status
    assert status["link"]["link_panshi_quiet"] is True
    assert status["link"]["link_evolve_style"] is True
    assert status["link"]["panshi"]["signal_received"] is False

    instance._write_ecosystem_status()
    path = os.path.join(instance._data_dir, "ecosystem_status.json")
    assert os.path.exists(path)
    with open(path, encoding="utf-8") as fh:
        on_disk = json.load(fh)
    assert on_disk["name"] == "astrbot_plugin_proactive_care"
    assert "summary" in on_disk
