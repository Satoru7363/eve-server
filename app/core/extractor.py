"""
Stream Extractor Utilities
Mirrors CloudStream M3u8Helper, VideoExtractors
"""
import re
import base64
import struct
from typing import Optional, List, Tuple
from loguru import logger

from app.core.http_client import http, cf_killer


# ══════════════════════════════════════════════════════════
#  Regex Patterns
# ══════════════════════════════════════════════════════════

M3U8_PATTERN  = re.compile(r'https?://[^\s"\'\\]+\.m3u8[^\s"\'\\]*')
MP4_PATTERN   = re.compile(r'https?://[^\s"\'\\]+\.mp4[^\s"\'\\]*')
FILE_PATTERN  = re.compile(r'"file"\s*:\s*"(https?://[^"]+)"')
SRC_PATTERN   = re.compile(r'src\s*[:=]\s*["\']([^"\']+)["\']')
IFRAME_PATTERN = re.compile(r'<iframe[^>]+src=["\']([^"\']+)["\']', re.I)


def find_m3u8(text: str) -> Optional[str]:
    m = M3U8_PATTERN.search(text)
    return m.group(0).replace("\\", "") if m else None


def find_mp4(text: str) -> Optional[str]:
    m = MP4_PATTERN.search(text)
    return m.group(0).replace("\\", "") if m else None


def find_file(text: str) -> Optional[str]:
    m = FILE_PATTERN.search(text)
    return m.group(1).replace("\\", "") if m else None


def find_stream(text: str) -> Optional[str]:
    return find_m3u8(text) or find_file(text) or find_mp4(text)


def find_iframe(html: str) -> Optional[str]:
    m = IFRAME_PATTERN.search(html)
    return m.group(1) if m else None


def find_all_m3u8(text: str) -> List[str]:
    return list(set(m.replace("\\", "") for m in M3U8_PATTERN.findall(text)))


def resolve_url(base: str, url: str) -> str:
    if url.startswith("http"):
        return url
    if url.startswith("//"):
        return "https:" + url
    if url.startswith("/"):
        from urllib.parse import urlparse
        parsed = urlparse(base)
        return f"{parsed.scheme}://{parsed.netloc}{url}"
    return base.rstrip("/") + "/" + url


# ══════════════════════════════════════════════════════════
#  RC4 Decryption (embed.su)
# ══════════════════════════════════════════════════════════

def rc4_decrypt(key: str, data: bytes) -> bytes:
    k = key.encode()
    S = list(range(256))
    j = 0
    for i in range(256):
        j = (j + S[i] + k[i % len(k)]) % 256
        S[i], S[j] = S[j], S[i]

    out = bytearray(len(data))
    x = y = 0
    for n in range(len(data)):
        x = (x + 1) % 256
        y = (y + S[x]) % 256
        S[x], S[y] = S[y], S[x]
        out[n] = data[n] ^ S[(S[x] + S[y]) % 256]
    return bytes(out)


def decode_embedsu(hash_str: str, encrypted: str) -> Optional[str]:
    try:
        padding = "=" * (4 - len(hash_str) % 4)
        hash_bytes = base64.b64decode(hash_str.replace("-", "+").replace("_", "/") + padding)
        key = bytes(reversed(hash_bytes)).decode("utf-8", errors="ignore")

        enc_padding = "=" * (4 - len(encrypted) % 4)
        enc_bytes = base64.b64decode(encrypted.replace("-", "+").replace("_", "/") + enc_padding)

        decrypted = rc4_decrypt(key, enc_bytes)
        return decrypted.decode("utf-8", errors="ignore")
    except Exception:
        try:
            enc_bytes = base64.b64decode(encrypted + "==")
            decrypted = rc4_decrypt(hash_str, enc_bytes)
            return decrypted.decode("utf-8", errors="ignore")
        except Exception as e:
            logger.error(f"RC4 decrypt failed: {e}")
            return None


# ══════════════════════════════════════════════════════════
#  Multi-level iframe resolver (up to 3 levels deep)
# ══════════════════════════════════════════════════════════

async def resolve_iframe_chain(
    url: str,
    referer: str = "",
    depth: int = 3,
    use_playwright: bool = False
) -> Optional[str]:
    """
    يتبع سلسلة iframes حتى يجد m3u8/mp4
    """
    current_url = url
    current_referer = referer

    for level in range(depth):
        logger.debug(f"iframe level {level}: {current_url[:80]}")

        if use_playwright:
            html, cookies = await cf_killer.get(current_url)
        else:
            html = await http.get(current_url, referer=current_referer)

        if not html:
            break

        # ابحث عن stream مباشرة
        stream = find_stream(html)
        if stream:
            logger.info(f"Found stream at level {level}: {stream[:60]}")
            return stream

        # ابحث عن iframe
        iframe_src = find_iframe(html)
        if not iframe_src:
            break

        next_url = resolve_url(current_url, iframe_src)
        current_referer = current_url
        current_url = next_url

    return None


# ══════════════════════════════════════════════════════════
#  M3U8 Quality Parser
# ══════════════════════════════════════════════════════════

def parse_m3u8_qualities(m3u8_content: str, base_url: str) -> List[dict]:
    """يستخرج قائمة الجودات من ملف m3u8 رئيسي"""
    qualities = []
    lines = m3u8_content.splitlines()

    for i, line in enumerate(lines):
        if line.startswith("#EXT-X-STREAM-INF"):
            # استخراج الجودة
            resolution = re.search(r"RESOLUTION=(\d+x\d+)", line)
            bandwidth = re.search(r"BANDWIDTH=(\d+)", line)

            if i + 1 < len(lines):
                url = lines[i + 1].strip()
                if not url.startswith("http"):
                    url = resolve_url(base_url, url)

                height = 0
                if resolution:
                    height = int(resolution.group(1).split("x")[1])

                qualities.append({
                    "url": url,
                    "resolution": resolution.group(1) if resolution else "auto",
                    "height": height,
                    "bandwidth": int(bandwidth.group(1)) if bandwidth else 0,
                    "label": f"{height}p" if height else "Auto",
                })

    return sorted(qualities, key=lambda x: x["height"], reverse=True)
