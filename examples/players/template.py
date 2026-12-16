"""Template for connecting your own model. Copy it and replace `scores`; everything else can stay.

    python scripts/match.py --player examples/players/template.py:Player=mine --seats 4 --games 8
"""
import numpy as np
import taverngym


class Player:
    def __init__(self) -> None:
        # Load your checkpoint here, once. One instance plays all of its seats.
        pass

    def scores(self, features: np.ndarray, cards: np.ndarray, game, seat: int) -> np.ndarray:
        """Your network: one score per action (length taverngym.N_ACTIONS), higher = better.

        This placeholder prefers upgrading, then playing, buying and refreshing, and never moves minions.
        """
        s = np.full(taverngym.N_ACTIONS, -9.0)
        s[0] = 0                # end turn
        s[1] = 1                # refresh
        s[3] = 4                # upgrade the Tavern
        s[8:16] = 2             # buy
        s[30:46] = 5            # pending choice (hero, Discover, target ...)
        s[46:126] = 3           # play from hand
        return s

    def act(self, game, seat: int) -> int:
        f, c = game.observe(seat)
        features = np.frombuffer(f, dtype="<f4")        # taverngym.OBS_FLOATS numbers, only what this seat may know
        cards = np.frombuffer(c, dtype="<i4")           # taverngym.OBS_CARDS card indices, 0 = empty
        legal = np.frombuffer(game.legal_mask(seat), dtype=np.uint8).astype(bool)
        s = np.where(legal, self.scores(features, cards, game, seat), -np.inf)
        return int(s.argmax())
