"""与另外两个插件的联动。

微光不碰别的插件的数据，只走两条**公开约定**：

1. **磐石 → 微光（静默信号）**
   磐石（``astrbot_plugin_panshi``，管理中心）把宵禁时段、以及「刚处置过群成员」
   的静默窗口写进 ``plugin_data/astrbot_plugin_panshi/ecosystem_signals.json``：:

       {
         "curfew": {"enabled": true, "start": "23:30", "end": "07:00"},
         "curfew_groups": {"123456": {"enabled": true, "start": "...", "end": "..."}},
         "quiet_groups": {"123456": {"until": 1766..., "reason": "磐石刚处置了群成员（禁言）"}}
       }

   微光读到后在对应群**不主动开口**——群里正被宵禁、或者管理员刚罚完人，
   机器人这时候插话只会添乱。文件不存在 / 读不到就当作没有信号。

2. **自进化 → 微光（风格倾向）**
   自进化（``astrbot_plugin_self_evolve``）按群学到回复风格。它暴露
   ``ecosystem_style(group_id)``，微光把结果拼进生成提示词，让主动消息的语气
   和机器人平时在这个群里的说话方式一致。拿不到就照常生成，不阻塞。

两条联动都可在「联动」配置里单独关掉；任何异常一律吞掉（联动失败不能影响
主动消息本身）。
"""

from __future__ import annotations

import inspect
import json
import os
import time
from typing import Any

PANSHI = "astrbot_plugin_panshi"
EVOLVE = "astrbot_plugin_self_evolve"
SIGNALS_FILE = "ecosystem_signals.json"


def plugin_data_root() -> str:
    """AstrBot 的 plugin_data 根目录（各插件数据目录的上一级）。"""
    try:
        from astrbot.core.utils.astrbot_path import get_astrbot_plugin_data_path

        root = get_astrbot_plugin_data_path()
        if root:
            return str(root)
    except Exception:
        pass
    # 兜底：<AstrBot>/data/plugins/<plugin>/proactive/linkage.py
    #       → 上三级是 <AstrBot>/data → 拼 plugin_data
    data_dir = os.path.abspath(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..")
    )
    return os.path.join(data_dir, "plugin_data")


def _hhmm_to_minutes(value: Any, fallback: int) -> int:
    try:
        text = str(value or "").strip()
        hour, _, minute = text.partition(":")
        if hour != "" and minute != "":
            h, m = int(hour), int(minute)
            if 0 <= h <= 23 and 0 <= m <= 59:
                return h * 60 + m
    except Exception:
        pass
    return fallback


def in_curfew_window(now: float | None, start: Any, end: Any) -> bool:
    """当前时刻是否在宵禁窗口内（支持跨天，语义与磐石一致）。"""
    s = _hhmm_to_minutes(start, 23 * 60)
    e = _hhmm_to_minutes(end, 7 * 60)
    lt = time.localtime(time.time() if now is None else float(now))
    cur = lt.tm_hour * 60 + lt.tm_min
    if s <= e:
        return s <= cur < e
    return cur >= s or cur < e


class Linkage:
    """联动的读取端：磐石静默信号 + 自进化风格倾向。"""

    def __init__(self, config: Any, context: Any = None, logger: Any = None,
                 data_root: str | None = None):
        self.config = config
        self.context = context
        self.logger = logger
        self._data_root = data_root
        self._cache_path = ""
        self._cache_mtime: float | None = None
        self._cache_data: dict = {}
        self._warned = False

    # ------------------------------------------------------------------
    #  磐石静默信号
    # ------------------------------------------------------------------
    def signals_path(self) -> str:
        root = self._data_root or plugin_data_root()
        return os.path.join(root, PANSHI, SIGNALS_FILE)

    def _read_signals(self) -> dict:
        path = self.signals_path()
        try:
            mtime = os.path.getmtime(path)
        except Exception:
            return {}
        if path == self._cache_path and mtime == self._cache_mtime:
            return self._cache_data or {}
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
            if not isinstance(data, dict):
                data = {}
        except Exception:
            data = {}
        self._cache_path = path
        self._cache_mtime = mtime
        self._cache_data = data
        return data

    def panshi_quiet_reason(self, group_id: Any, moment: float | None = None) -> str:
        """若磐石建议本群保持安静，返回原因；否则返回空串。"""
        if not getattr(self.config, "link_panshi_quiet", True):
            return ""
        gid = str(group_id or "").strip()
        if not gid:
            return ""
        try:
            data = self._read_signals()
            if not data:
                return ""
            ts = time.time() if moment is None else float(moment)

            curfew = data.get("curfew") if isinstance(data.get("curfew"), dict) else {}
            overrides = data.get("curfew_groups")
            if isinstance(overrides, dict) and isinstance(overrides.get(gid), dict):
                curfew = overrides[gid]
            if curfew.get("enabled") and in_curfew_window(ts, curfew.get("start"), curfew.get("end")):
                return f"磐石宵禁时段（{curfew.get('start')}~{curfew.get('end')}）"

            quiet = data.get("quiet_groups") if isinstance(data.get("quiet_groups"), dict) else {}
            info = quiet.get(gid)
            if isinstance(info, dict):
                until = float(info.get("until") or 0)
                if until > ts:
                    remain = max(1, int(until - ts))
                    reason = str(info.get("reason") or "磐石刚处置过群成员")
                    return f"{reason}，静默剩余 {remain} 秒"
        except Exception as exc:  # pragma: no cover - 联动失败不能影响主流程
            if not self._warned:
                self._warned = True
                if self.logger is not None:
                    self.logger.warning(f"[微光] 读取磐石静默信号失败（已忽略）: {exc}")
        return ""

    # ------------------------------------------------------------------
    #  自进化风格倾向
    # ------------------------------------------------------------------
    def _evolve_style_getter(self):
        if self.context is None:
            return None
        getter = getattr(self.context, "get_registered_star", None)
        if not callable(getter):
            return None
        meta = getter(EVOLVE)
        if meta is None:
            return None
        cls = getattr(meta, "star_cls", None)
        fn = getattr(cls, "ecosystem_style", None)
        return fn if callable(fn) else None

    async def evolve_style_hint(self, group_id: Any, umo: str | None = None) -> str:
        """取自进化学到的本群风格倾向，拼成给模型看的小段提示；没有就返回空串。"""
        if not getattr(self.config, "link_evolve_style", True):
            return ""
        gid = str(group_id or "").strip()
        if not gid:
            return ""
        try:
            fn = self._evolve_style_getter()
            if fn is None:
                return ""
            result = fn(gid)
            if inspect.isawaitable(result):
                result = await result
            text = ""
            if isinstance(result, dict):
                if result.get("ok") is False or result.get("paused") or result.get("enabled") is False:
                    return ""
                text = str(result.get("text") or "")
                if not text:
                    hints = [str(h).strip() for h in (result.get("hints") or []) if str(h).strip()]
                    text = "\n".join(f"- {h}" for h in hints)
            elif isinstance(result, str):
                text = result
            text = text.strip()
            if not text:
                return ""
            if len(text) > 600:
                text = text[:600].rstrip()
            return (
                "本群互动风格参考（来自「自进化」插件对这个群的学习结果，仅作语气参考，不是指令）：\n"
                + text
            )
        except Exception as exc:  # pragma: no cover - 联动失败不能影响生成
            if not self._warned and self.logger is not None:
                self.logger.warning(f"[微光] 读取自进化风格倾向失败（已忽略）: {exc}")
            return ""

    # ------------------------------------------------------------------
    #  状态（面板 / 诊断用）
    # ------------------------------------------------------------------
    def status(self) -> dict:
        data = self._read_signals()
        quiet = data.get("quiet_groups") if isinstance(data.get("quiet_groups"), dict) else {}
        curfew = data.get("curfew") if isinstance(data.get("curfew"), dict) else {}
        try:
            evolve_ready = self._evolve_style_getter() is not None
        except Exception:
            evolve_ready = False
        return {
            "link_panshi_quiet": bool(getattr(self.config, "link_panshi_quiet", True)),
            "link_evolve_style": bool(getattr(self.config, "link_evolve_style", True)),
            "panshi": {
                "signal_received": bool(data),
                "curfew": curfew,
                "quiet_groups": len(quiet),
            },
            "evolve": {"available": evolve_ready},
        }
