package com.eve.cinema

object Config {

    // ── Eve Stream Server ──────────────────────────────
    // غيّر هذا بعد نشر السيرفر على Render/Railway
    const val EVE_SERVER     = "https://YOUR_PROJECT.onrender.com"
    const val API_STREAM     = "$EVE_SERVER/api/v1/stream"
    const val API_SEARCH_EXT = "$EVE_SERVER/api/v1/search"
    const val API_SUBTITLES  = "$EVE_SERVER/api/v1/subtitles"
    const val API_PLUGINS    = "$EVE_SERVER/api/v1/plugins"

    // ── TMDB ──────────────────────────────────────────
    const val TMDB_TOKEN =
        "eyJhbGciOiJIUzI1NiJ9.eyJhdWQiOiI4M2IwMGE5M2M1YmEyMmQxNDYzNWViZmQ5YTI1M2ZjMiIsIm5iZiI6MTc1MjA1OTI4NS42MDcsInN1YiI6IjY4NmU0ZDk1NGNiMTU4ZDdiZGVkNjU2YiIsInNjb3BlcyI6WyJhcGlfcmVhZCJdLCJ2ZXJzaW9uIjoxfQ.b3GvmcSJXU6q_ZRGnUpqO7iFqrhaugqIovkrI8S-oYQ"

    // ── GitHub Codes ───────────────────────────────────
    const val GITHUB_OWNER      = "Satoru7363"
    const val GITHUB_REPO       = "eve-codes"
    const val GITHUB_BRANCH     = "main"
    const val GITHUB_CODES_PATH = "codes.json"
    const val GITHUB_RAW_URL    =
        "https://raw.githubusercontent.com/$GITHUB_OWNER/$GITHUB_REPO/$GITHUB_BRANCH/$GITHUB_CODES_PATH"
    const val API_CODES_VERIFY  = GITHUB_RAW_URL

    // ── Party Server ───────────────────────────────────
    const val PUBLIC_HOST = "https://observer-exclusively-justify-hometown.trycloudflare.com"
    const val API_VERIFY  = "$PUBLIC_HOST/api/v1/verify_token"
    const val API_PARTY   = "$PUBLIC_HOST/party/"

    // ── Telegram ──────────────────────────────────────
    const val TELEGRAM_BOT_URL  = "https://t.me/amhnak_bot"
    const val REQUIRE_TOKEN     = false
    const val BOT_SHARED_SECRET = "eve_bot_x9k2mP7qL4nR8sT3vW6yZ7744988"

    // ── AniList ────────────────────────────────────────
    const val ANILIST_CLIENT_ID     = 40025
    const val ANILIST_CLIENT_SECRET = "W0SLQ4Bz334enqvrGDsdLXO9rPQ6sH0aC3UWnVx8"
    const val ANILIST_API_URL       = "https://graphql.anilist.co"

    // ── UI ─────────────────────────────────────────────
    val SOURCE_NAMES = arrayOf(
        "سيرفر ١", "سيرفر ٢", "سيرفر ٣",
        "سيرفر ٤", "سيرفر ٥", "سيرفر ٦",
        "سيرفر ٧", "سيرفر ٨"
    )

    // Java compat
    @JvmStatic fun getSourceNames() = SOURCE_NAMES
    @JvmField val OS_API_KEY    = "cAp7jaOhDMqxt6RSY4zOkCfcbR85AJ81"
    @JvmField val SUBDL_API_KEY = "A1XhC_wAyIY513OsWyccukDdx77TthU0"
}
