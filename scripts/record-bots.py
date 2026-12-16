"""Record one game between the engine's own scripted bots, as an example of the recording format (see engine/viewer.py).

    python scripts/record-bots.py SEED [OUT.json]

To record your own players, keep the same loop and replace g.bot_action(seat) with their choice.
"""
import json
import sys
from pathlib import Path

import taverngym


def main() -> None:
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    out = Path(sys.argv[2] if len(sys.argv) > 2 else f"data/recordings/bots_{seed}.json")
    config: dict = {}
    g = taverngym.Game(seed=seed, config_json=json.dumps(config, sort_keys=True))
    steps = []
    while not g.is_over():
        moved = False
        for seat in range(8):
            if not g.is_over() and g.needs_action(seat):
                action = int(g.bot_action(seat))
                g.step(seat, action)
                steps.append([seat, action])
                moved = True
        if not moved:
            break
    rec = {
        "seed": seed, "config": config, "steps": steps, "players": {str(i): f"Bot {i + 1}" for i in range(8)},
        "meta": {"placements": list(g.placements()), "turns": g.turn, "races": json.loads(g.view(0)).get("lobby_races") or [],
                 "note": f"引擎自带脚本对局 · taverngym {taverngym.version()} / 游戏 {taverngym.game_version()}"},
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(out, "steps", len(steps), "turns", g.turn, "placements", rec["meta"]["placements"])


if __name__ == "__main__":
    main()
