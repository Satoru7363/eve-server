"""
VidSrc Provider — vidsrc.xyz / vidsrc.me / vidsrc.pro
أقوى المصادر العالمية — يدعم TMDB مباشرة
"""
import re
from typing import List, Optional
from bs4 import BeautifulSoup

from app.models.schemas import (
    SearchResult, MediaDetails, StreamSource, TvType, Quality
)
from app.providers.base_provider import BaseProvider
from app.core.extractor import find_m3u8, find_mp4, find_iframe, resolve_url


class VidSrcXyzProvider(BaseProvider):

    @property
    def name(self): return "VidSrc"

    @property
    def base_url(self): return "https://vidsrc.xyz"

    @property
    def supported_types(self): return [TvType.MOVIE, TvType.TV, TvType.ANIME]

    @property
    def priority(self): return 1

    async def search(self, query: str, tv_type=None) -> List[SearchResult]:
        return []  # VidSrc لا يدعم البحث — يعمل بـ TMDB ID مباشرة

    async def get_details(self, source_url: str) -> Optional[MediaDetails]:
        return None  # يعمل بـ TMDB ID

    async def get_streams(self, source_url: str, season: int = 1, episode: int = 1) -> List[StreamSource]:
        """
        source_url هنا = tmdb_id + type
        مثال: "movie:550" أو "tv:1396"
        """
        try:
            parts = source_url.split(":")
            media_type = parts[0] if len(parts) > 1 else "movie"
            tmdb_id = parts[1] if len(parts) > 1 else source_url

            embed_url = self._build_embed_url(tmdb_id, media_type, season, episode)
            self.log(f"Fetching: {embed_url}")

            html = await self.get(embed_url, "https://vidsrc.xyz/")
            if not html:
                return []

            stream_url = await self._extract_from_html(html, embed_url)
            if stream_url:
                return [self.make_stream(stream_url, referer=embed_url)]

            return []
        except Exception as e:
            self.error(f"get_streams: {e}")
            return []

    def _build_embed_url(self, tmdb_id: str, media_type: str, season: int, episode: int) -> str:
        if media_type == "tv":
            return f"{self.base_url}/embed/tv?tmdb={tmdb_id}&season={season}&episode={episode}"
        return f"{self.base_url}/embed/movie?tmdb={tmdb_id}"

    async def _extract_from_html(self, html: str, base_url: str, depth: int = 3) -> Optional[str]:
        if depth == 0:
            return None

        # ابحث مباشرة
        url = find_m3u8(html) or find_mp4(html)
        if url:
            return url

        # file: "..."
        file_match = re.search(r'"file"\s*:\s*"(https?://[^"]+)"', html)
        if file_match:
            return file_match.group(1).replace("\\", "")

        # iframe
        iframe_src = find_iframe(html)
        if iframe_src:
            resolved = resolve_url(base_url, iframe_src)
            self.log(f"Following iframe (depth {depth}): {resolved[:60]}")
            iframe_html = await self.get(resolved, base_url)
            if iframe_html:
                return await self._extract_from_html(iframe_html, resolved, depth - 1)

        return None


class VidSrcMeProvider(VidSrcXyzProvider):

    @property
    def name(self): return "VidSrcMe"

    @property
    def base_url(self): return "https://vidsrc.me"

    @property
    def priority(self): return 2

    def _build_embed_url(self, tmdb_id, media_type, season, episode):
        if media_type == "tv":
            return f"{self.base_url}/embed/tv?tmdb={tmdb_id}&season={season}&episode={episode}"
        return f"{self.base_url}/embed/movie?tmdb={tmdb_id}"
