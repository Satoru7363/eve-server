"""
Eve Stream Server — Data Models
Mirrors CloudStream data structures
"""
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from enum import Enum


# ══════════════════════════════════════════════════════════
#  Enums
# ══════════════════════════════════════════════════════════

class TvType(str, Enum):
    MOVIE   = "movie"
    TV      = "tv"
    ANIME   = "anime"
    CARTOON = "cartoon"
    LIVE    = "live"


class Quality(str, Enum):
    AUTO  = "Auto"
    SD    = "360p"
    HD    = "720p"
    FHD   = "1080p"
    UHD   = "4K"


# ══════════════════════════════════════════════════════════
#  Search
# ══════════════════════════════════════════════════════════

class SearchResult(BaseModel):
    id:          str
    title:       str
    arabic_title: Optional[str] = None
    poster_url:  Optional[str] = None
    year:        Optional[int]  = None
    type:        TvType         = TvType.MOVIE
    source:      str
    source_url:  str
    rating:      Optional[float] = None
    genres:      List[str]       = []


class SearchResponse(BaseModel):
    query:   str
    results: List[SearchResult]
    total:   int
    source:  str


# ══════════════════════════════════════════════════════════
#  Details
# ══════════════════════════════════════════════════════════

class Episode(BaseModel):
    number:    int
    title:     Optional[str] = None
    url:       str
    season:    int = 1
    thumbnail: Optional[str] = None
    duration:  Optional[int] = None  # seconds
    aired:     Optional[str] = None


class Season(BaseModel):
    number:   int
    title:    Optional[str] = None
    episodes: List[Episode] = []


class MediaDetails(BaseModel):
    id:           str
    title:        str
    arabic_title: Optional[str]  = None
    description:  Optional[str]  = None
    poster_url:   Optional[str]  = None
    backdrop_url: Optional[str]  = None
    year:         Optional[int]  = None
    rating:       Optional[float] = None
    genres:       List[str]       = []
    type:         TvType          = TvType.MOVIE
    source:       str
    source_url:   str
    seasons:      List[Season]    = []
    episodes:     List[Episode]   = []  # for flat anime
    duration:     Optional[int]   = None
    country:      Optional[str]   = None
    language:     Optional[str]   = None
    status:       Optional[str]   = None  # ongoing, completed
    tags:         List[str]       = []


# ══════════════════════════════════════════════════════════
#  Streams
# ══════════════════════════════════════════════════════════

class SubtitleTrack(BaseModel):
    url:      str
    language: str = "ar"
    label:    str = "العربية"
    format:   str = "srt"  # srt, vtt, ass


class StreamSource(BaseModel):
    url:         str
    source_name: str
    quality:     Quality       = Quality.AUTO
    priority:    int           = 99
    referer:     str           = ""
    headers:     Dict[str, str] = {}
    is_m3u8:     bool          = False
    is_direct:   bool          = False


class StreamResponse(BaseModel):
    success:   bool
    primary:   Optional[StreamSource] = None
    streams:   List[StreamSource]     = []
    subtitles: List[SubtitleTrack]    = []
    count:     int                    = 0
    error:     Optional[str]          = None
    cached:    bool                   = False


# ══════════════════════════════════════════════════════════
#  Plugins
# ══════════════════════════════════════════════════════════

class PluginManifest(BaseModel):
    id:          str
    name:        str
    version:     str
    author:      str
    description: str
    url:         str           # Download URL
    icon_url:    Optional[str] = None
    types:       List[TvType]  = []
    languages:   List[str]     = ["ar"]
    enabled:     bool          = True
    installed:   bool          = False


class PluginRegistry(BaseModel):
    plugins:  List[PluginManifest] = []
    updated:  Optional[str]        = None


# ══════════════════════════════════════════════════════════
#  API Requests
# ══════════════════════════════════════════════════════════

class StreamRequest(BaseModel):
    tmdb_id:    str
    type:       TvType = TvType.MOVIE
    season:     int    = 1
    episode:    int    = 1
    title:      str    = ""
    arabic_title: str  = ""
    sources:    List[str] = []  # empty = all sources


class SubtitleRequest(BaseModel):
    tmdb_id: str
    type:    TvType = TvType.MOVIE
    season:  int    = 1
    episode: int    = 1
    lang:    str    = "ar"
