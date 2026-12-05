"""Haftalık rapor: kayıtlardan hesaplanır, model kullanılmaz.

Aynı fonksiyon hem GET /parent/home hem öğretmen paneli için kullanılır.
"""
from __future__ import annotations

import json
import sqlite3
from collections import Counter
from datetime import datetime

from .catalog import Catalog
from .timeutil import iso, week_start

OUTCOMES = ("independent", "assisted", "not_done", "unclear")


def week_report(conn: sqlite3.Connection, cat: Catalog, student_id: str, now: datetime | None = None) -> dict:
    start = week_start(now)
    start_iso = iso(start)
    rows = conn.execute(
        "SELECT goal_id, outcome, observations FROM attempts WHERE student_id = ? AND created_at >= ?",
        (student_id, start_iso),
    ).fetchall()
    last = conn.execute(
        "SELECT MAX(created_at) AS t FROM attempts WHERE student_id = ?", (student_id,)
    ).fetchone()["t"]

    outcomes = {o: 0 for o in OUTCOMES}
    by_goal = {
        g["id"]: {"goal_id": g["id"], "goal_title": g["title"], "total": 0, **{o: 0 for o in OUTCOMES}}
        for g in cat.goals
    }
    obs = Counter()
    for r in rows:
        outcomes[r["outcome"]] += 1
        bg = by_goal.get(r["goal_id"])
        if bg is not None:
            bg["total"] += 1
            bg[r["outcome"]] += 1
        for code in json.loads(r["observations"]):
            if code in cat.observation_codes:
                obs[code] += 1

    order = list(cat.observation_codes)
    top = sorted(obs.items(), key=lambda kv: (-kv[1], order.index(kv[0])))[:3]
    return {
        "week_start": start_iso,
        "total": len(rows),
        "outcomes": outcomes,
        # v5: yalnız bu hafta denemesi olan hedefler, katalog sırasıyla
        "by_goal": [bg for bg in by_goal.values() if bg["total"] > 0],
        "top_observations": [
            {"code": c, "label": cat.observation_codes[c], "count": n} for c, n in top
        ],
        "last_activity_at": last,
    }
