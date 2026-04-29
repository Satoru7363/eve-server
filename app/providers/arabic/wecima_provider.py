"""
WeCima Provider — wecima.show
مصدر عربي ضخم للأفلام والمسلسلات
"""
import re
from typing import List, Optional
from urllib.parse import quote_plus

from app.models.schemas import (
    SearchResult, MediaDetails, StreamSource, Episode, Season, TvType
)
from app.providers.base_provider import BaseProvider
from app.core.http_client import http, cf_killer
from app.core.extractor import find_m3u8, find_mp4, find_iframe, resolve_url


class WeCimaProvider(BaseProvider):

    @property
    def name(self): return "WeCima"

    @property
    def base_url(self): return "https://wecima.show"

    @property
    def supported_types(self): return [TvType.MOVIE, TvType.TV, TvType.ANIME]

    @property
    def priority(self): return 7

    @property
    def use_cloudflare_bypass(self): return True

    async def search(self, query: str, tv_type=None) -> List[SearchResult]:
        results = []
        try:
            url = f"{self.base_url}/?s={quote_plus(query)}"
            html, _ = await cf_killer.get(url)
            if not html:
                return []

            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "lxml")

            for item in soup.select(".Thumb--GridItem, .GridItem, article")[:20]:
                a = item.select_one("a")
                if not a:
                    continue
                img = item.select_one("img")
                title = a.get("title", "") or img.get("alt", "") if img else a.get_text(strip=True)
                poster = img.get("src", img.get("data-src", "")) if img else ""
                href = a.get("href", "")
                tv_t = TvType.TV if any(x in href for x in ["series", "مسلسل"]) else TvType.MOVIE

                results.append(SearchResult(
                    id=href, title=title, poster_url=poster,
                    type=tv_t, source=self.name, source_url=href
                ))
        except Exception as e:
            self.error(f"search: {e}")
        return results

    async def get_details(self, source_url: str) -> Optional[MediaDetails]:
        try:
            html, _ = await cf_killer.get(source_url)
            if not html:
                return None

            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "lxml")

            title = (soup.select_one("h1.Title") or soup.select_one("h1")).get_text(strip=True) if soup.select_one("h1") else ""
            poster_el = soup.select_one(".Poster img, .Thumb img")
            poster = poster_el.get("src", poster_el.get("data-src", "")) if poster_el else ""
            desc_el = soup.select_one(".StoryMovieContent, .Description")
            desc = desc_el.get_text(strip=True) if desc_el else ""

            is_series = bool(soup.select(".Episodes--Seasons--Episodes a"))

            if not is_series:
                return MediaDetails(
                    id=source_url, title=title, description=desc,
                    poster_url=poster, type=TvType.MOVIE,
                    source=self.name, source_url=source_url
                )

            seasons = []
            season_links = soup.select(".Episodes--Seasons--Episodes a")

            if not season_links:
                # حلقات مباشرة
                eps = []
                for i, ep_a in enumerate(soup.select(".Episodes--SSection a")):
                    ep_num_match = re.search(r"\d+", ep_a.get_text())
                    ep_num = int(ep_num_match.group()) if ep_num_match else i + 1
                    eps.append(Episode(number=ep_num, url=ep_a.get("href", ""), season=1))
                seasons.append(Season(number=1, episodes=eps))
            else:
                for s_idx, s_a in enumerate(season_links):
                    s_num = s_idx + 1
                    s_url = s_a.get("href", "")
                    if not s_url:
                        continue
                    s_html, _ = await cf_killer.get(s_url)
                    if not s_html:
                        continue
                    s_soup = BeautifulSoup(s_html, "lxml")
                    eps = []
                    for i, ep_a in enumerate(s_soup.select(".Episodes--SSection a")):
                        ep_num_match = re.search(r"\d+", ep_a.get_text())
                        ep_num = int(ep_num_match.group()) if ep_num_match else i + 1
                        eps.append(Episode(number=ep_num, url=ep_a.get("href", ""), season=s_num))
                    seasons.append(Season(number=s_num, episodes=eps))

            return MediaDetails(
                id=source_url, title=title, description=desc,
                poster_url=poster, type=TvType.TV,
                source=self.name, source_url=source_url, seasons=seasons
            )
        except Exception as e:
            self.error(f"get_details: {e}")
            return None

    async def get_streams(self, source_url: str, season: int = 1, episode: int = 1) -> List[StreamSource]:
        try:
            target_url = source_url

            if "|ep:" in source_url:
                target_url = source_url.split("|ep:")[1]

            html, _ = await cf_killer.get(target_url)
            if not html:
                return []

            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "lxml")

            iframe = soup.select_one("iframe[src*='watch'], iframe[src*='player'], iframe[data-src]")
            if not iframe:
                return []

            iframe_src = iframe.get("src") or iframe.get("data-src", "")
            if not iframe_src:
                return []

            stream_url = await cf_killer.intercept_m3u8(iframe_src)
            if stream_url:
                return [self.make_stream(stream_url, referer=iframe_src)]

            iframe_html = await http.get(iframe_src, referer=target_url)
            stream_url = find_m3u8(iframe_html) or find_mp4(iframe_html)
            if stream_url:
                return [self.make_stream(stream_url, referer=iframe_src)]

            return []
        except Exception as e:
            self.error(f"get_streams: {e}")
            return []
