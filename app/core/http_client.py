"""
Eve HTTP Client — CloudStream-style app.get() / app.post()
Handles: Normal HTTP, Cloudflare bypass, JS rendering
"""
import asyncio
import hashlib
import json
import random
import time
from typing import Optional, Dict, Any, Tuple
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential


# ══════════════════════════════════════════════════════════
#  User Agents Pool
# ══════════════════════════════════════════════════════════

UA_POOL = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]


def random_ua() -> str:
    return random.choice(UA_POOL)


# ══════════════════════════════════════════════════════════
#  Base Headers
# ══════════════════════════════════════════════════════════

def base_headers(referer: str = "", ua: str = "") -> Dict[str, str]:
    return {
        "User-Agent": ua or random_ua(),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "ar,en-US;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "cross-site" if referer else "none",
        "Sec-Ch-Ua": '"Chromium";v="124", "Not-A.Brand";v="99"',
        "Sec-Ch-Ua-Mobile": "?0",
        "Sec-Ch-Ua-Platform": '"Windows"',
        **({"Referer": referer} if referer else {}),
    }


def json_headers(referer: str = "") -> Dict[str, str]:
    h = base_headers(referer)
    h["Accept"] = "application/json, text/plain, */*"
    h["Sec-Fetch-Dest"] = "empty"
    h["Sec-Fetch-Mode"] = "cors"
    h["X-Requested-With"] = "XMLHttpRequest"
    if referer:
        origin = f"{urlparse(referer).scheme}://{urlparse(referer).netloc}"
        h["Origin"] = origin
    return h


# ══════════════════════════════════════════════════════════
#  HTTP Client (mirrors CloudStream app.get/post)
# ══════════════════════════════════════════════════════════

class EveHttpClient:

    def __init__(self):
        self._client: Optional[httpx.AsyncClient] = None
        self._cf_cookies: Dict[str, Dict] = {}  # domain → cookies

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(20.0, connect=10.0),
                follow_redirects=True,
                http2=True,
                limits=httpx.Limits(max_connections=100, max_keepalive_connections=30),
            )
        return self._client

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=3))
    async def get(
        self,
        url: str,
        referer: str = "",
        headers: Optional[Dict] = None,
        cookies: Optional[Dict] = None,
        timeout: float = 15.0,
    ) -> str:
        client = await self._get_client()
        h = {**base_headers(referer), **(headers or {})}
        domain = urlparse(url).netloc

        # أضف كوكيز Cloudflare المحفوظة
        all_cookies = {**self._cf_cookies.get(domain, {}), **(cookies or {})}

        try:
            resp = await client.get(url, headers=h, cookies=all_cookies, timeout=timeout)
            resp.raise_for_status()
            return resp.text
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 403:
                logger.warning(f"403 from {url} — might be Cloudflare")
            raise

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=3))
    async def post(
        self,
        url: str,
        data: Any = None,
        json_data: Any = None,
        referer: str = "",
        headers: Optional[Dict] = None,
        timeout: float = 15.0,
    ) -> str:
        client = await self._get_client()
        h = {**base_headers(referer), **(headers or {})}
        if json_data is not None:
            h["Content-Type"] = "application/json"

        resp = await client.post(
            url, data=data, json=json_data,
            headers=h, timeout=timeout
        )
        resp.raise_for_status()
        return resp.text

    async def get_json(self, url: str, referer: str = "", headers: Optional[Dict] = None) -> Any:
        h = {**json_headers(referer), **(headers or {})}
        text = await self.get(url, referer=referer, headers=h)
        if not text:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return None

    async def get_doc(self, url: str, referer: str = "") -> BeautifulSoup:
        html = await self.get(url, referer=referer)
        return BeautifulSoup(html, "lxml")

    def save_cf_cookies(self, domain: str, cookies: Dict):
        self._cf_cookies[domain] = cookies
        logger.info(f"Saved CF cookies for {domain}")

    async def close(self):
        if self._client and not self._client.is_closed:
            await self._client.aclose()


# ══════════════════════════════════════════════════════════
#  Cloudflare Killer — Playwright based
# ══════════════════════════════════════════════════════════

class CloudflareKiller:
    """
    تتجاوز Cloudflare عبر Playwright (headless Chrome حقيقي)
    تُستخدم فقط عند الحاجة — أبطأ لكن تعمل 100%
    """

    def __init__(self):
        self._playwright = None
        self._browser = None
        self._initialized = False

    async def initialize(self):
        if self._initialized:
            return
        try:
            from playwright.async_api import async_playwright
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-web-security",
                    "--disable-features=VizDisplayCompositor",
                ]
            )
            self._initialized = True
            logger.info("Playwright initialized ✅")
        except Exception as e:
            logger.error(f"Playwright init failed: {e}")
            self._initialized = False

    async def get(self, url: str, wait_for: str = "networkidle", timeout: int = 30000) -> Tuple[str, Dict]:
        """Returns (html_content, cookies)"""
        if not self._initialized:
            await self.initialize()
        if not self._initialized:
            return "", {}

        context = await self._browser.new_context(
            user_agent=random_ua(),
            viewport={"width": 1920, "height": 1080},
            extra_http_headers={
                "Accept-Language": "ar,en-US;q=0.9,en;q=0.8",
            }
        )

        page = await context.new_page()
        try:
            await page.goto(url, wait_until=wait_for, timeout=timeout)

            # انتظر حل Cloudflare Challenge
            for _ in range(10):
                title = await page.title()
                if "Just a moment" not in title and "Checking" not in title:
                    break
                await asyncio.sleep(2)

            content = await page.content()
            cookies_list = await context.cookies()
            cookies = {c["name"]: c["value"] for c in cookies_list}

            return content, cookies
        except Exception as e:
            logger.error(f"Playwright error for {url}: {e}")
            return "", {}
        finally:
            await context.close()

    async def intercept_m3u8(self, url: str, timeout: int = 30000) -> Optional[str]:
        """يعترض أول طلب m3u8 يصدر من الصفحة"""
        if not self._initialized:
            await self.initialize()
        if not self._initialized:
            return None

        m3u8_found = asyncio.Event()
        m3u8_url = {"value": None}

        context = await self._browser.new_context(user_agent=random_ua())
        page = await context.new_page()

        async def handle_request(request):
            req_url = request.url
            if ".m3u8" in req_url and not m3u8_found.is_set():
                m3u8_url["value"] = req_url
                m3u8_found.set()

        page.on("request", handle_request)

        try:
            await page.goto(url, timeout=timeout)
            await asyncio.wait_for(m3u8_found.wait(), timeout=25)
            return m3u8_url["value"]
        except asyncio.TimeoutError:
            logger.warning(f"m3u8 intercept timeout for {url}")
            return None
        except Exception as e:
            logger.error(f"intercept error: {e}")
            return None
        finally:
            await context.close()

    async def close(self):
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()


# ══════════════════════════════════════════════════════════
#  Singleton Instances
# ══════════════════════════════════════════════════════════

http = EveHttpClient()
cf_killer = CloudflareKiller()
