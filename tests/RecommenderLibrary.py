"""Robot Framework keywords that call the artist recommender's own Python code.

Used by test_1.robot for the logic-level tests (no browser needed) and to reset the
saved profile before each browser test.
"""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parent.parent          # the project folder
sys.path.insert(0, str(ROOT))

import numpy as np                                       # noqa: E402
from src.catalogue import load                           # noqa: E402
import src.features as F                                 # noqa: E402

PROFILE = ROOT / "data" / "profile.json"
BACKUP = ROOT / "data" / "profile.json.before-tests"


class RecommenderLibrary:
    ROBOT_LIBRARY_SCOPE = "SUITE"

    def __init__(self):
        self.cat = load(str(ROOT / "data" / "artists.sqlite"))

    # ------------------------------------------------------------ setup ----
    def back_up_saved_profile(self):
        """Keep the user's own saved picks safe while the tests run."""
        if PROFILE.exists():
            PROFILE.replace(BACKUP)

    def restore_saved_profile(self):
        """Put the user's own saved picks back after the tests."""
        PROFILE.unlink(missing_ok=True)
        if BACKUP.exists():
            BACKUP.replace(PROFILE)

    def reset_saved_profile(self, look="Plain"):
        """Start the app with no likes or dislikes, in the given look (Plain, Terminal or Vaporwave)."""
        PROFILE.write_text(json.dumps({"_settings": {"theme": look}}))

    # ---------------------------------------------------------- lookups ----
    def artist_index(self, name):
        """Catalogue position of the first artist with exactly this name."""
        for i, n in enumerate(self.cat.names):
            if n == name:
                return i
        raise AssertionError(f"Artist not in catalogue: {name}")

    def artist_names(self, indexes):
        return [self.cat.names[int(i)] for i in indexes]

    def artist_kinds(self, indexes):
        return [self.cat.kinds[int(i)] for i in indexes]

    # ------------------------------------------------------ recommender ----
    def get_recommendations(self, likes, dislikes=(), mode="Safe bets", count=15,
                            niche=0.0, variety=0.25, artist_type="Any"):
        """Recommendation list (catalogue positions) exactly as the app computes it."""
        liked = [self.artist_index(n) for n in likes]
        disliked = [self.artist_index(n) for n in dislikes]
        allowed = F.filter_mask(self.cat, [], [], artist_type)
        return F.discover(self.cat, liked, disliked, mode=mode, n=int(count), penalty=0.5,
                          niche=float(niche), variety=float(variety), more=[], less=[],
                          allowed=allowed)

    def get_journey(self, start, destination, stops):
        return F.journey(self.cat, self.artist_index(start), self.artist_index(destination),
                         steps=int(stops))

    def random_artists(self, count, seed):
        rng = np.random.default_rng(int(seed))
        return [self.cat.names[int(i)] for i in rng.choice(self.cat.size, int(count), replace=False)]
