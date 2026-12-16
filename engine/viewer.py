"""Recorded-game viewer: step through a finished eight-player game and watch it from any seat.

A recording is a small JSON file. The engine is deterministic, so the seed, the config and the global order of actions
are enough to rebuild every state and every combat:

    {"seed": 1, "config": {...}, "steps": [[seat, action], ...],
     "players": {"0": "name", ...},                       # optional display names
     "meta": {"placements": [...], "turns": 17, "races": [...], "note": ""}}  # optional

Recordings are read from data/recordings and examples/recordings, or from the folders in BGSIM_RECORDINGS
(separated by os.pathsep). A recording only replays on the engine version it was made with.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import taverngym

PROJECT = Path(__file__).resolve().parent.parent


def folders() -> list[Path]:
    raw = os.environ.get("BGSIM_RECORDINGS")
    if raw:
        return [Path(p) for p in raw.split(os.pathsep) if p]
    return [PROJECT / "data" / "recordings", PROJECT / "examples" / "recordings"]


def files() -> dict[str, Path]:
    """Key shown to the browser -> path. Only listed files can be opened."""
    return {f"{i}/{p.name}": p for i, d in enumerate(folders()) if d.is_dir() for p in sorted(d.glob("*.json"))}


def load(key: str) -> dict:
    path = files().get(key)
    if path is None:
        raise ValueError("没有这个录像")
    rec = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rec.get("steps"), list) or "seed" not in rec:
        raise ValueError("录像格式不对")
    return rec


def new_game(rec: dict):
    return taverngym.Game(seed=int(rec["seed"]), config_json=json.dumps(rec.get("config") or {}, sort_keys=True))


def players(g) -> list[dict]:
    return json.loads(g.state_json())["players"]


class Viewer:
    """One open recording. The caller holds the session lock."""

    def __init__(self, server) -> None:
        self.s = server          # the server module: its projections are reused
        self.rec = self.game = self.key = None
        self.i = self.seat = 0
        self.out: dict[int, int] = {}
        self.finals: dict[tuple, dict] = {}

    def list(self) -> dict:
        rows = []
        for key, path in files().items():
            try:
                rec = load(key)
                meta = rec.get("meta") or {}
                names, places = rec.get("players") or {}, meta.get("placements") or []
                rows.append({
                    "file": key, "title": path.stem, "mtime": path.stat().st_mtime, "races": meta.get("races") or [],
                    "turns": meta.get("turns"), "note": meta.get("note") or "",
                    "places": [{"seat": i, "name": names.get(str(i)), "place": places[i] if i < len(places) else None} for i in range(8)],
                })
            except (OSError, ValueError) as exc:
                rows.append({"file": key, "title": path.stem, "mtime": 0, "error": str(exc)[:120]})
        rows.sort(key=lambda r: (-r["mtime"], r["title"]))
        return {"games": rows}

    def final(self, key: str) -> dict:
        """Last warband of every seat, by placement, and the turn each seat was eliminated (replays the whole game once)."""
        path = files().get(key)
        cache = (key, path.stat().st_mtime if path else 0)
        if cache in self.finals:
            return self.finals[cache]
        rec = load(key)
        g, last, out = new_game(rec), {}, {}
        turn = g.turn
        for seat, action in rec["steps"]:
            if action == 0:      # end of turn: the board that goes into combat
                me = json.loads(g.view(seat)).get("me") or {}
                last[seat] = {"board": [self.s.mini(m) for m in me.get("board") or []], "tier": me.get("tier")}
            g.step(seat, action)
            if g.turn != turn:
                for i, p in enumerate(players(g)):
                    if not p["alive"]:
                        out.setdefault(i, turn)
                turn = g.turn
        state, places, names = players(g), list(g.placements()), rec.get("players") or {}
        seats = []
        for i, p in enumerate(state):
            if not p["alive"]:
                out.setdefault(i, g.turn)
            me = json.loads(g.view(i)).get("me") or {}
            end = last.get(i) or {"board": [], "tier": me.get("tier")}
            seats.append({"seat": i, "name": names.get(str(i)), "place": places[i], "hero": self.s.card_brief(me.get("hero")),
                          "health": p["health"] + p["armor"], "alive": bool(p["alive"]), "outTurn": out.get(i), **end})
        seats.sort(key=lambda x: x["place"] or 9)
        want = (rec.get("meta") or {}).get("placements")
        if want and list(want) != places:
            raise ValueError("回放结果和录像记录不一致：引擎版本和录制时不同")
        res = {"file": key, "turns": g.turn, "seats": seats}
        self.finals[cache] = res
        return res

    def open(self, key: str, seat: int) -> dict:
        rec = load(key)
        if any(len(x) != 2 for x in rec["steps"]):
            raise ValueError("录像格式不对")
        self.out = {s["seat"]: s["outTurn"] for s in self.final(key)["seats"]}
        self.rec, self.game, self.key, self.i, self.seat = rec, new_game(rec), key, 0, seat % 8
        self.game.set_record_log(True)
        return self.state()

    def close(self) -> dict:
        self.rec = self.game = self.key = None
        return {"ok": True}

    def step(self) -> dict:
        """Advance to the watched seat's next action, or to the end of the round (then the combat is returned)."""
        g, steps, turn = self.game, self.rec["steps"], self.game.turn
        while self.i < len(steps) and not g.is_over():
            seat, action = steps[self.i]
            g.step(seat, action)
            self.i += 1
            if g.turn != turn:
                return self.state(with_combats=True)
            if seat == self.seat:
                break
        return self.state(with_combats=g.is_over())

    def look(self, seat: int) -> dict:
        self.seat = seat % 8
        return self.state()

    def state(self, with_combats: bool = False) -> dict:
        s, g, rec = self.s, self.game, self.rec
        game = s.compact_view(json.loads(g.view(self.seat)), with_combats, s.seat_stats(g.log()), seat=self.seat,
                              profile=s.SESSION.profile)
        alive = [bool(p["alive"]) for p in players(g)]
        for o in game.get("opponents") or []:     # a viewer may see every current board
            i = int(o["id"])
            me = json.loads(g.view(i)).get("me") or {}
            o["seenBoard"] = [s.mini(m) for m in me.get("board") or []]
            o["seenTurn"] = g.turn
            o["outTurn"] = None if alive[i] else self.out.get(i)
        meta = rec.get("meta") or {}
        return {
            "game": game, "revision": self.i, "canUndo": False, "catalogVersion": s.SESSION.catalog["version"],
            "viewer": {"file": self.key, "i": self.i, "n": len(rec["steps"]), "seat": self.seat, "turn": g.turn,
                       "over": g.is_over() or self.i >= len(rec["steps"]), "names": rec.get("players") or {},
                       "races": meta.get("races") or [], "note": meta.get("note") or "", "placements": meta.get("placements"),
                       "alive": alive, "outTurn": [None if alive[i] else self.out.get(i) for i in range(8)]},
        }

    def post(self, path: str, body: dict) -> dict:
        if path == "/api/viewer/open":
            return self.open(str(body.get("file") or ""), int(body.get("seat") or 0))
        if path == "/api/viewer/close":
            return self.close()
        if self.game is None:
            raise ValueError("先选一局录像")
        if path == "/api/viewer/step":
            return self.step()
        if path == "/api/viewer/seat":
            return self.look(int(body.get("seat") or 0))
        raise ValueError("未知操作")
