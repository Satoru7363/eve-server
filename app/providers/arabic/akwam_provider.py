"""Akwam Provider — ak.sv"""
import re
from typing import List, Optional
from urllib.parse import quote_plus
from app.models.schemas import SearchResult, MediaDetails, StreamSource, Episode, Season, TvType
from app.providers.base_provider import BaseProvider
from app.core.http_client import http, cf_killer
from app.core.extractor import find_m3u8, find_mp4

class AkwamProvider(BaseProvider):
    @property
    def name(self): return "Akwam"
    @property
    def base_url(self): return "https://ak.sv"
    @property
    def supported_types(self): return [TvType.MOVIE, TvType.TV, TvType.ANIME]
    @property
    def priority(self): return 8
    @property
    def use_cloudflare_bypass(self): return True

    async def search(self, query: str, tv_type=None) -> List[SearchResult]:
        results = []
        try:
            url = f"{self.base_url}/search/{quote_plus(query)}"
            html, _ = await cf_killer.get(url)
            if not html: return []
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "lxml")
            for item in soup.select(".movie-container, article")[:20]:
                a = item.select_one("a")
                if not a: continue
                img = item.select_one("img")
                title = img.get("alt", "") if img else a.get_text(strip=True)
                poster = img.get("src", img.get("data-src", "")) if img else ""
                href = a.get("href", "")
                tv_t = TvType.ANIME if "/anime/" in href else (TvType.TV if "/series/" in href else TvType.MOVIE)
                results.append(SearchResult(id=href, title=title, poster_url=poster, type=tv_t, source=self.name, source_url=href))
        except Exception as e:
            self.error(f"search: {e}")
        return results

    async def get_details(self, source_url: str) -> Optional[MediaDetails]:
        return None

    async def get_streams(self, source_url: str, season: int = 1, episode: int = 1) -> List[StreamSource]:
        try:
            target_url = source_url.split("|ep:")[1] if "|ep:" in source_url else source_url
            html, _ = await cf_killer.get(target_url)
            if not html: return []
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "lxml")
            for dl in soup.select("a.download-btn, a[href*='.mp4']"):
                href = dl.get("href", "")
                if href and ".mp4" in href:
                    return [self.make_stream(href, referer=target_url)]
            iframe = soup.select_one("iframe")
            if not iframe: return []
            iframe_src = iframe.get("src", "")
            if iframe_src.startswith("//"): iframe_src = "https:" + iframe_src
            stream_url = await cf_killer.intercept_m3u8(iframe_src)
            if not stream_url:
                iframe_html = await http.get(iframe_src, referer=target_url)
                stream_url = find_m3u8(iframe_html) or find_mp4(iframe_html)
            if stream_url: return [self.make_stream(stream_url, referer=iframe_src)]
            return []
        except Exception as e:
            self.error(f"get_streams: {e}")
            return []
