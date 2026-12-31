"""Your favorites as an art source: the pieces kept with the heart, whichever
source they first came from. They were stored whole (title, artist, image
address), so listing them needs no network."""
from __future__ import annotations

from sources.base import ArtSource, Artwork


class FavoritesSource(ArtSource):
    name = "favorites"
    last_pool = "favorites"

    def __init__(self, history) -> None:
        self.history = history

    def candidates(self, opts, count: int = 100) -> list[Artwork]:
        return self.history.favorite_arts()
