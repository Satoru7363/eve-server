"""
HiAnime Provider — hianime.to (Zoro)
أقوى مصدر للأنمي الياباني مع ترجمة عربية
"""
import re
import json
from typing import List, Optional
from urllib.parse import quote_plus

from app.models.schemas import (
    SearchResult, MediaDetails, StreamSource,
    Episode, Season, SubtitleTrack, TvType
)
from app.providers.base_provider import BaseProvider
from app.core.http_client import http, cf_killer
from app.core.extractor import find_m3u8, find_mp4


class HiAnimeProvider(BaseProvider):

    @property
    def name(self): return "HiAnime"

    @property
    def base_url(self): return "https://hianime.to"

    @property
    def supported_types(self): return [TvType.ANIME]

    @property
    def priority(self): return 8

    @property
    def use_cloudflare_bypass(self): return True

    async def search(self, query: str, tv_type=None) -> List[SearchResult]:
        results = []
        try:
            url = f"{self.base_url}/search?keyword={quote_plus(query)}"
            html, _ = await cf_killer.get(url)
            if not html:
                return []

            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "lxml")

            for item in soup.select(".film_list-wrap .flw-item")[:20]:
                a = item.select_one(".film-name a")
                img = item.select_one("img")
                if not a:
                    continue

                title = a.get_text(strip=True)
                href = self.base_url + a.get("href", "")
                poster = img.get("data-src", img.get("src", "")) if img else ""

                results.append(SearchResult(
                    id=href, title=title, poster_url=poster,
                    type=TvType.ANIME, source=self.name, source_url=href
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

            title = ""
            title_el = soup.select_one(".film-name.dynamic-name") or soup.select_one("h2.film-name")
            if title_el:
                title = title_el.get_text(strip=True)

            poster_el = soup.select_one(".film-poster img")
            poster = poster_el.get("src", poster_el.get("data-src", "")) if poster_el else ""

            desc_el = soup.select_one(".film-description .text")
            desc = desc_el.get_text(strip=True) if desc_el else ""

            # استخراج الـ anime ID
            anime_id = source_url.split("-")[-1].split("?")[0]

            # جلب قائمة الحلقات
            eps_data = await http.get_json(
                f"{self.base_url}/ajax/v2/episode/list/{anime_id}",
                referer=source_url
            )

            episodes = []
            if eps_data and eps_data.get("html"):
                eps_soup = BeautifulSoup(eps_data["html"], "lxml")
                for i, ep_a in enumerate(eps_soup.select("a.ep-item")):
                    ep_num = int(ep_a.get("data-number", i + 1))
                    ep_id = ep_a.get("data-id", "")
                    ep_title = ep_a.get("title", f"الحلقة {ep_num}")
                    episodes.append(Episode(
                        number=ep_num,
                        title=ep_title,
                        url=f"{self.base_url}/watch/{anime_id}?ep={ep_id}",
                        season=1
                    ))

            return MediaDetails(
                id=source_url, title=title, description=desc,
                poster_url=poster, type=TvType.ANIME,
                source=self.name, source_url=source_url,
                seasons=[Season(number=1, episodes=episodes)] if episodes else [],
                episodes=episodes
            )
        except Exception as e:
            self.error(f"get_details: {e}")
            return None

    async def get_streams(self, source_url: str, season: int = 1, episode: int = 1) -> List[StreamSource]:
        try:
            # source_url = "anime:ANIME_ID" or full URL
            parts = source_url.split(":")
            if parts[0] == "anime" and len(parts) > 1:
                anime_id = parts[1]
                ep_num = episode
            else:
                # جلب الحلقة من التفاصيل
                details = await self.get_details(source_url)
                if not details or not details.episodes:
                    return []
                ep = next((e for e in details.episodes if e.number == episode), None)
                if not ep:
                    return []
                ep_url = ep.url
                ep_id = ep_url.split("ep=")[-1]
                return await self._get_stream_by_ep_id(ep_id, source_url)

            # جلب الحلقة المطلوبة
            eps_data = await http.get_json(
                f"{self.base_url}/ajax/v2/episode/list/{anime_id}",
                referer=f"{self.base_url}/watch/{anime_id}"
            )
            if not eps_data:
                return []

            from bs4 import BeautifulSoup
            eps_soup = BeautifulSoup(eps_data.get("html", ""), "lxml")
            target_ep = eps_soup.select_one(f'a[data-number="{ep_num}"]')
            if not target_ep:
                return []

            ep_id = target_ep.get("data-id", "")
            return await self._get_stream_by_ep_id(ep_id, f"{self.base_url}/watch/{anime_id}")

        except Exception as e:
            self.error(f"get_streams: {e}")
            return []

    async def _get_stream_by_ep_id(self, ep_id: str, referer: str) -> List[StreamSource]:
        try:
            # جلب قائمة السيرفرات
            servers_data = await http.get_json(
                f"{self.base_url}/ajax/v2/episode/servers?episodeId={ep_id}",
                referer=referer
            )
            if not servers_data:
                return []

            from bs4 import BeautifulSoup
            servers_soup = BeautifulSoup(servers_data.get("html", ""), "lxml")

            # جرب كل سيرفر
            for server_div in servers_soup.select(".server-item")[:3]:
                server_id = server_div.get("data-id", "")
                if not server_id:
                    continue

                src_data = await http.get_json(
                    f"{self.base_url}/ajax/v2/episode/sources?id={server_id}",
                    referer=referer
                )
                if not src_data:
                    continue

                link = src_data.get("link", "")
                if not link:
                    continue

                # استخراج m3u8 من iframe
                stream_url = await cf_killer.intercept_m3u8(link)
                if stream_url:
                    return [self.make_stream(stream_url, referer=link)]

                # محاولة مباشرة
                iframe_html = await http.get(link, referer=referer)
                stream_url = find_m3u8(iframe_html) or find_mp4(iframe_html)
                if stream_url:
                    return [self.make_stream(stream_url, referer=link)]

            return []
        except Exception as e:
            self.error(f"_get_stream_by_ep_id: {e}")
            return []
