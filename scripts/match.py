"""Let models play eight-player games against each other and save the games for the viewer.

    python scripts/match.py --player examples/players/template.py:Player --seats 4 --games 8

Each --player fills as many seats as the --seats value at the same position; the rest are the engine's scripted bots.
A player is "bot", "random" or FILE.py:CLASS, optionally followed by "=LABEL". See AGENTS.md for the class.
Seats rotate by one every game. Prints the average place, first-place rate and top-4 rate of every label.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import random
from pathlib import Path

import taverngym

END = 0
MAX_ACTIONS_PER_TURN = 200      # a player that never ends its turn is stopped here


class Bot:
    def act(self, game, seat: int) -> int:
        return game.bot_action(seat)


class Random:
    def __init__(self) -> None:
        self.rng = random.Random(0)

    def act(self, game, seat: int) -> int:
        return self.rng.choice([a for a, ok in enumerate(game.legal_mask(seat)) if ok])


def load_player(spec: str):
    """'FILE.py:CLASS=LABEL' -> (label, player)."""
    source, _, label = spec.partition("=")
    if source in ("bot", "random"):
        return label or source, Bot() if source == "bot" else Random()
    path, _, cls = source.rpartition(":")
    if not path:
        raise SystemExit(f"--player {spec}: expected FILE.py:CLASS")
    module_spec = importlib.util.spec_from_file_location(Path(path).stem, path)
    module = importlib.util.module_from_spec(module_spec)
    module_spec.loader.exec_module(module)
    return label or Path(path).stem, getattr(module, cls)()


def play(seed: int, config: dict, table: list) -> dict:
    """One game; table[seat] = (label, player). Returns the recording."""
    g = taverngym.Game(seed=seed, config_json=json.dumps(config, sort_keys=True))
    steps, used, turn = [], [0] * 8, g.turn
    while not g.is_over():
        moved = False
        for seat in range(8):
            if g.is_over() or not g.needs_action(seat):
                continue
            if g.turn != turn:
                used, turn = [0] * 8, g.turn
            legal = g.legal_mask(seat)
            if used[seat] >= MAX_ACTIONS_PER_TURN:
                action = END if legal[END] else next(a for a, ok in enumerate(legal) if ok)
            else:
                action = int(table[seat][1].act(g, seat))
            if not (0 <= action < len(legal) and legal[action]):
                raise SystemExit(f"{table[seat][0]} (seat {seat}, turn {g.turn}) chose illegal action {action}")
            g.step(seat, action)
            steps.append([seat, action])
            used[seat] += 1
            moved = True
        if not moved:
            break
    return {
        "seed": seed, "config": config, "steps": steps, "players": {str(i): table[i][0] for i in range(8)},
        "meta": {"placements": list(g.placements()), "turns": g.turn, "races": json.loads(g.view(0)).get("lobby_races") or [],
                 "note": f"taverngym {taverngym.version()} / 游戏 {taverngym.game_version()}"},
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--player", action="append", default=[], help="bot, random or FILE.py:CLASS, optionally =LABEL; repeatable")
    ap.add_argument("--seats", action="append", type=int, default=[], help="seats of the --player at the same position (default 1)")
    ap.add_argument("--games", type=int, default=1)
    ap.add_argument("--seed", type=int, default=1, help="seed of the first game; the next ones count up")
    ap.add_argument("--config", default="{}", help="engine config as JSON")
    ap.add_argument("--save", type=int, default=3, help="how many games to save for the viewer")
    ap.add_argument("--out", default="data/recordings")
    args = ap.parse_args()

    table = []
    for i, spec in enumerate(args.player):
        label, player = load_player(spec)
        table += [(label, player)] * (args.seats[i] if i < len(args.seats) else 1)
    if len(table) > 8:
        ap.error("more than 8 seats")
    table += [("bot", Bot())] * (8 - len(table))

    out, places = Path(args.out), {}
    for n in range(args.games):
        seats = table[-(n % 8):] + table[:-(n % 8)] if n % 8 else table
        rec = play(args.seed + n, json.loads(args.config), seats)
        for (label, _), place in zip(seats, rec["meta"]["placements"]):
            places.setdefault(label, []).append(place)
        print(f"game {n + 1}/{args.games} seed {rec['seed']} turns {rec['meta']['turns']} "
              + " ".join(f"{p}:{label}" for p, (label, _) in sorted(zip(rec["meta"]["placements"], seats), key=lambda x: x[0])), flush=True)
        if n < args.save:
            out.mkdir(parents=True, exist_ok=True)
            path = out / f"match_{rec['seed']}.json"
            path.write_text(json.dumps(rec, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            print("  saved", path)
    print(f"\n{'player':20} {'seats':>6} {'avg place':>10} {'1st':>7} {'top 4':>7}")
    for label, p in sorted(places.items(), key=lambda x: sum(x[1]) / len(x[1])):
        print(f"{label:20} {len(p):6} {sum(p) / len(p):10.2f} {p.count(1) / len(p):7.1%} {sum(x <= 4 for x in p) / len(p):7.1%}")


if __name__ == "__main__":
    main()
