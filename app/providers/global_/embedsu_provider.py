"""
EmbedSu Provider — embed.su (RC4 encrypted)
SuperEmbed + MultiEmbed + AutoEmbed providers
"""
import re
import json
from typing import List, Optional

from app.models.schemas import SearchResult, MediaDetails, StreamSource, SubtitleTrack, TvType
from app.providers.base_provider import BaseProvider
from app.core.http_client import http
from app.core.extractor import find_m3u8, find_mp4, decode_embedsu


class EmbedSuProvider(BaseProvider):

    @property
    def name(self): return "EmbedSu"

    @property
    def base_url(self): return "https://embed.su"

    @property
    def supported_types(self): return [TvType.MOVIE, TvType.TV]

    @property
    def priority(self): return 3

    async def search(self, query: str, tv_type=None) -> List[SearchResult]:
        return []

    async def get_details(self, source_url: str) -> Optional[MediaDetails]:
        return None

    async def get_streams(self, source_url: str, season: int = 1, episode: int = 1) -> List[StreamSource]:
        try:
            parts = source_url.split(":")
            media_type = parts[0]
            tmdb_id = parts[1] if len(parts) > 1 else source_url

            embed_url = (
                f"{self.base_url}/embed/tv/{tmdb_id}/{season}/{episode}"
                if media_type == "tv"
                else f"{self.base_url}/embed/movie/{tmdb_id}"
            )

            self.log(f"Fetching: {embed_url}")
            html = await http.get(embed_url, referer="")
            if not html:
                return []

            # استخراج hash
            hash_match = (
                re.search(r'data-hash=[\'"]([A-Za-z0-9+/=_-]{20,})[\'"]', html) or
                re.search(r'/api/e/([A-Za-z0-9+/=_-]{20,})', html) or
                re.search(r'"hash"\s*:\s*"([A-Za-z0-9+/=_-]{20,})"', html)
            )
            if not hash_match:
                self.warn("Hash not found")
                return []

            hash_str = hash_match.group(1)

            api_resp = await http.get(f"{self.base_url}/api/e/{hash_str}", referer=embed_url)
            if not api_resp:
                return []

            data = json.loads(api_resp)
            encrypted = data.get("source", "")
            if not encrypted:
                return []

            decrypted = decode_embedsu(hash_str, encrypted)
            if not decrypted:
                return []

            stream_url = find_m3u8(decrypted) or find_mp4(decrypted)
            if not stream_url and decrypted.startswith("http"):
                stream_url = decrypted.strip()

            if not stream_url:
                return []

            # استخراج الترجمات
            subtitles = []
            for sub in data.get("subtitles", []):
                url = sub.get("url") or sub.get("file", "")
                lang = sub.get("language") or sub.get("lang", "")
                if url:
                    subtitles.append(SubtitleTrack(
                        url=url, language=lang, label=lang,
                        format="vtt" if url.endswith(".vtt") else "srt"
                    ))

            stream = self.make_stream(stream_url, referer=embed_url)
            return [stream]

        except Exception as e:
            self.error(f"get_streams: {e}")
            return []


class AutoEmbedProvider(BaseProvider):

    @property
    def name(self): return "AutoEmbed"

    @property
    def base_url(self): return "https://autoembed.cc"

    @property
    def supported_types(self): return [TvType.MOVIE, TvType.TV, TvType.ANIME]

    @property
    def priority(self): return 4

    async def search(self, query, tv_type=None): return []
    async def get_details(self, source_url): return None

    async def get_streams(self, source_url: str, season: int = 1, episode: int = 1) -> List[StreamSource]:
        try:
            parts = source_url.split(":")
            media_type = parts[0]
            tmdb_id = parts[1] if len(parts) > 1 else source_url

            api_url = (
                f"https://tom.autoembed.cc/api/getVideoSource?type=tv&id={tmdb_id}&season={season}&episode={episode}"
                if media_type == "tv"
                else f"https://tom.autoembed.cc/api/getVideoSource?type=movie&id={tmdb_id}"
            )

            data = await http.get_json(api_url, referer=f"{self.base_url}/")
            if not data:
                return []

            url = (
                data.get("videoSource") or data.get("url") or data.get("stream") or
                (data.get("sources") or [{}])[0].get("file", "") if data.get("sources") else ""
            )

            if not url:
                return []

            return [self.make_stream(url, referer=f"{self.base_url}/")]
        except Exception as e:
            self.error(f"get_streams: {e}")
            return []


class MultiEmbedProvider(BaseProvider):

    @property
    def name(self): return "MultiEmbed"

    @property
    def base_url(self): return "https://multiembed.mov"

    @property
    def supported_types(self): return [TvType.MOVIE, TvType.TV]

    @property
    def priority(self): return 5

    async def search(self, query, tv_type=None): return []
    async def get_details(self, source_url): return None

    async def get_streams(self, source_url: str, season: int = 1, episode: int = 1) -> List[StreamSource]:
        try:
            parts = source_url.split(":")
            media_type = parts[0]
            tmdb_id = parts[1] if len(parts) > 1 else source_url

            embed_url = (
                f"{self.base_url}/directstream.php?video_id={tmdb_id}&tmdb=1&s={season}&e={episode}"
                if media_type == "tv"
                else f"{self.base_url}/directstream.php?video_id={tmdb_id}&tmdb=1"
            )

            html = await http.get(embed_url, referer=self.base_url)
            url = find_m3u8(html) or find_mp4(html)
            if not url:
                return []

            return [self.make_stream(url, referer=embed_url)]
        except Exception as e:
            self.error(f"get_streams: {e}")
            return []
