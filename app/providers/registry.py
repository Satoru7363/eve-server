"""Provider Registry"""
import asyncio
from typing import List, Optional
from loguru import logger
from app.models.schemas import SearchResult, StreamSource, TvType, StreamResponse
from app.providers.base_provider import BaseProvider
from app.providers.global_.vidsrc_provider import VidSrcXyzProvider, VidSrcMeProvider
from app.providers.global_.embedsu_provider import EmbedSuProvider, AutoEmbedProvider, MultiEmbedProvider
from app.providers.arabic.faselhd_provider import FaselHDProvider
from app.providers.arabic.wecima_provider import WeCimaProvider
from app.providers.arabic.akwam_provider import AkwamProvider
from app.providers.anime.anime_providers import HiAnimeProvider, GogoAnimeProvider, AnimePaheProvider

ALL_PROVIDERS: List[BaseProvider] = [
    VidSrcXyzProvider(), VidSrcMeProvider(),
    EmbedSuProvider(), AutoEmbedProvider(), MultiEmbedProvider(),
    FaselHDProvider(), WeCimaProvider(), AkwamProvider(),
    HiAnimeProvider(), GogoAnimeProvider(), AnimePaheProvider(),
]

def get_provider(name: str) -> Optional[BaseProvider]:
    for p in ALL_PROVIDERS:
        if p.name.lower() == name.lower(): return p
    return None

def get_providers_for_type(tv_type: TvType) -> List[BaseProvider]:
    return [p for p in ALL_PROVIDERS if tv_type in p.supported_types]

async def get_streams_parallel(tmdb_id, tv_type, season=1, episode=1, provider_names=None, timeout=25.0) -> StreamResponse:
    source_url = f"{tv_type.value}:{tmdb_id}"
    providers = ALL_PROVIDERS
    if provider_names:
        providers = [p for p in ALL_PROVIDERS if p.name in provider_names]
    providers = sorted(providers, key=lambda p: p.priority)

    async def try_provider(provider):
        try:
            return await asyncio.wait_for(provider.get_streams(source_url, season, episode), timeout=timeout)
        except asyncio.TimeoutError:
            logger.warning(f"[{provider.name}] timeout")
            return []
        except Exception as e:
            logger.error(f"[{provider.name}] {e}")
            return []

    results_list = await asyncio.gather(*[try_provider(p) for p in providers], return_exceptions=True)
    all_streams = []
    for provider, result in zip(providers, results_list):
        if isinstance(result, list) and result:
            for stream in result:
                if stream and stream.url:
                    logger.info(f"✅ [{provider.name}] {stream.url[:60]}")
                    all_streams.append(stream)

    all_streams.sort(key=lambda s: s.priority)
    if not all_streams:
        return StreamResponse(success=False, error="لم يتم العثور على مصادر بث", count=0)
    return StreamResponse(success=True, primary=all_streams[0], streams=all_streams, count=len(all_streams))

async def search_all_providers(query, tv_type=None, providers_filter=None) -> List[SearchResult]:
    providers = get_providers_for_type(tv_type) if tv_type else ALL_PROVIDERS
    if providers_filter:
        providers = [p for p in providers if p.name in providers_filter]
    async def try_search(p):
        try: return await asyncio.wait_for(p.search(query, tv_type), timeout=15.0)
        except: return []
    results = await asyncio.gather(*[try_search(p) for p in providers])
    all_results = []
    for r in results:
        if isinstance(r, list): all_results.extend(r)
    return all_results
