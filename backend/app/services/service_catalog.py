"""Curated parental control service catalog and DNS domain-to-service classifier."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ServiceDefinition:
    """Represents a 1-click blockable app, service, or parental safety category."""

    id: str
    name: str
    category: str
    description: str
    domains: tuple[str, ...]
    extra_regexes: tuple[str, ...] = ()
    recommended_for_kids: bool = False

    @property
    def group_name(self) -> str:
        return f"ncc_svc_{self.id}"

    def compiled_pihole_regexes(self) -> list[str]:
        """Compile clean, compact Pi-hole FTL POSIX ERE regex patterns."""
        patterns: list[str] = []
        if self.domains:
            escaped = [re.escape(d) for d in self.domains]
            joined = "|".join(escaped)
            patterns.append(f"(^|\\.)({joined})$")
        patterns.extend(self.extra_regexes)
        return patterns


BLOCKABLE_SERVICES: tuple[ServiceDefinition, ...] = (
    ServiceDefinition(
        id="tiktok",
        name="TikTok",
        category="Social Media",
        description="Blocks TikTok app feeds, short-form video CDNs, and ByteDance APIs.",
        domains=(
            "tiktok.com",
            "tiktokv.com",
            "tiktokcdn.com",
            "tiktokcdn-us.com",
            "byteoversea.com",
            "ibytedtos.com",
            "musical.ly",
        ),
        recommended_for_kids=True,
    ),
    ServiceDefinition(
        id="youtube",
        name="YouTube",
        category="Video & Streaming",
        description="Blocks YouTube web, mobile apps, Shorts, and googlevideo media streams.",
        domains=(
            "youtube.com",
            "youtu.be",
            "googlevideo.com",
            "ytimg.com",
            "youtubei.googleapis.com",
            "youtube-nocookie.com",
            "yt3.ggpht.com",
        ),
    ),
    ServiceDefinition(
        id="instagram",
        name="Instagram",
        category="Social Media",
        description="Blocks Instagram feeds, Reels, Stories, direct messages, and media CDNs.",
        domains=(
            "instagram.com",
            "cdninstagram.com",
            "ig.me",
        ),
        recommended_for_kids=True,
    ),
    ServiceDefinition(
        id="snapchat",
        name="Snapchat",
        category="Social Media",
        description="Blocks Snapchat messaging, Spotlight, Snap Map, and media endpoints.",
        domains=(
            "snapchat.com",
            "sc-cdn.net",
            "snapkit.com",
            "snapads.com",
        ),
        recommended_for_kids=True,
    ),
    ServiceDefinition(
        id="facebook",
        name="Facebook & Messenger",
        category="Social Media",
        description="Blocks Facebook social feeds, Messenger chat, and fbcdn media.",
        domains=(
            "facebook.com",
            "fb.com",
            "fbcdn.net",
            "messenger.com",
            "fbsbx.com",
        ),
    ),
    ServiceDefinition(
        id="x_twitter",
        name="X (Twitter)",
        category="Social Media",
        description="Blocks X/Twitter timelines, media hosting, and t.co link resolution.",
        domains=(
            "x.com",
            "twitter.com",
            "twimg.com",
            "t.co",
        ),
        recommended_for_kids=True,
    ),
    ServiceDefinition(
        id="reddit",
        name="Reddit",
        category="Social Media",
        description="Blocks Reddit forums, image/video hosting, and mobile API clients.",
        domains=(
            "reddit.com",
            "redd.it",
            "redditmedia.com",
            "redditstatic.com",
        ),
        recommended_for_kids=True,
    ),
    ServiceDefinition(
        id="roblox",
        name="Roblox",
        category="Gaming",
        description="Blocks Roblox launcher, game servers, avatar assets, and rbxcdn.",
        domains=(
            "roblox.com",
            "rbxcdn.com",
            "robloxlabs.com",
            "rbx.com",
        ),
    ),
    ServiceDefinition(
        id="discord",
        name="Discord",
        category="Messaging & Chat",
        description="Blocks Discord voice, chat servers, communities, and attachment CDNs.",
        domains=(
            "discord.com",
            "discordapp.com",
            "discordapp.net",
            "discord.gg",
            "discord.media",
        ),
        recommended_for_kids=True,
    ),
    ServiceDefinition(
        id="fortnite",
        name="Fortnite & Epic Games",
        category="Gaming",
        description="Blocks Fortnite matchmaking, Epic Games Store, and Unreal online services.",
        domains=(
            "fortnite.com",
            "epicgames.com",
            "epicgames.dev",
            "unrealengine.com",
        ),
    ),
    ServiceDefinition(
        id="steam",
        name="Steam",
        category="Gaming",
        description="Blocks Steam store, community chat, downloads, and multiplayer APIs.",
        domains=(
            "steampowered.com",
            "steamcommunity.com",
            "steamstatic.com",
            "steamcontent.com",
            "steamgames.com",
        ),
    ),
    ServiceDefinition(
        id="twitch",
        name="Twitch",
        category="Video & Streaming",
        description="Blocks Twitch live streams, chat, and video distribution servers.",
        domains=(
            "twitch.tv",
            "ttvnw.net",
            "jtvnw.net",
            "twitchcdn.net",
        ),
    ),
    ServiceDefinition(
        id="netflix",
        name="Netflix",
        category="Video & Streaming",
        description="Blocks Netflix streaming apps, catalog browsing, and Open Connect video.",
        domains=(
            "netflix.com",
            "nflxvideo.net",
            "nflxso.net",
            "nflximg.net",
            "nflxext.com",
        ),
    ),
    ServiceDefinition(
        id="doh_bypass",
        name="DoH & DNS Bypass Guard",
        category="Safety & Security",
        description="Prevents browsers and Private Relay from bypassing Pi-hole parental DNS controls.",
        domains=(
            "use-application-dns.net",
            "mask.icloud.com",
            "mask-h2.icloud.com",
            "dns.google",
            "cloudflare-dns.com",
            "mozilla.cloudflare-dns.com",
            "dns.quad9.net",
            "doh.opendns.com",
            "dns.adguard-dns.com",
            "dns.nextdns.io",
            "doh.cleanbrowsing.org",
        ),
        recommended_for_kids=True,
    ),
    ServiceDefinition(
        id="adult_nsfw",
        name="Adult & NSFW Content",
        category="Safety & Security",
        description="Blocks major explicit/adult video, cam, and NSFW platforms via pattern rules.",
        domains=(
            "pornhub.com",
            "phncdn.com",
            "xvideos.com",
            "xnxx.com",
            "xhamster.com",
            "onlyfans.com",
            "chaturbate.com",
            "redtube.com",
            "youporn.com",
            "spankbang.com",
            "stripchat.com",
            "brazzers.com",
            "rule34.xxx",
            "nhentai.net",
        ),
        extra_regexes=(
            "(^|\\.)(pornhub|xvideos|xnxx|xhamster|redtube|youporn|spankbang|chaturbate|stripchat|onlyfans)\\.[a-z0-9.-]+$",
        ),
        recommended_for_kids=True,
    ),
    ServiceDefinition(
        id="gambling",
        name="Gambling & Betting",
        category="Safety & Security",
        description="Blocks online casinos, sportsbooks, and crypto betting sites.",
        domains=(
            "bet365.com",
            "draftkings.com",
            "fanduel.com",
            "stake.com",
            "pokerstars.com",
            "williamhill.com",
            "betfair.com",
            "888casino.com",
            "roobet.com",
            "1xbet.com",
            "bovada.lv",
            "betmgm.com",
        ),
        extra_regexes=(
            "(^|\\.)(bet365|draftkings|fanduel|pokerstars|888casino|roobet|1xbet|betmgm)\\.[a-z0-9.-]+$",
        ),
        recommended_for_kids=True,
    ),
)

SERVICE_BY_ID: dict[str, ServiceDefinition] = {s.id: s for s in BLOCKABLE_SERVICES}
SERVICE_BY_GROUP_NAME: dict[str, ServiceDefinition] = {
    s.group_name: s for s in BLOCKABLE_SERVICES
}

# Passive domain-suffix directory for clean device activity insights on non-blocked services
PASSIVE_DOMAIN_SIGNATURES: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("whatsapp.com", "whatsapp.net"), "WhatsApp", "Messaging & Chat"),
    (("telegram.org", "t.me", " telesco.pe"), "Telegram", "Messaging & Chat"),
    (("signal.org",), "Signal", "Messaging & Chat"),
    (("icloud.com", "apple.com", "mzstatic.com", "apple-dns.net", "cdn-apple.com", "aaplimg.com"), "Apple & iCloud", "System & Cloud"),
    (("disneyplus.com", "bamgrid.com", "dssott.com"), "Disney+", "Video & Streaming"),
    (("primevideo.com", "aiv-cdn.net", "pv-cdn.net"), "Prime Video", "Video & Streaming"),
    (("spotify.com", "scdn.co", "spotifycdn.com"), "Spotify", "Music & Audio"),
    (("minecraft.net", "mojang.com"), "Minecraft", "Gaming"),
    (("playstation.com", "playstation.net", "sonyentertainmentnetwork.com"), "PlayStation Network", "Gaming"),
    (("xboxlive.com", "xbox.com", "gamepass.com"), "Xbox Live", "Gaming"),
    (("nintendo.com", "nintendo.net"), "Nintendo Online", "Gaming"),
    (("doubleclick.net", "googlesyndication.com", "googleadservices.com", "google-analytics.com", "app-measurement.com", "adjust.com", "appsflyer.com", "branch.io", "scorecardresearch.com", "taboola.com", "outbrain.com", "criteo.com", "adnxs.com"), "Ads & Analytics", "Ads & Trackers"),
    (("google.com", "googleapis.com", "gstatic.com", "1e100.net", "googleusercontent.com"), "Google Services", "Search & Productivity"),
    (("microsoft.com", "live.com", "office.com", "office365.com", "sfx.ms", "msftconnecttest.com", "windows.com", "bing.com"), "Microsoft & Office", "Search & Productivity"),
    (("openai.com", "chatgpt.com", "anthropic.com", "claude.ai"), "AI Assistants", "Search & Productivity"),
    (("github.com", "githubusercontent.com", "gitlab.com", "npmjs.org", "pypi.org"), "Developer Platforms", "Search & Productivity"),
    (("amazon.com", "amazon.co.uk", "amazonaws.com", "cloudfront.net"), "Amazon & AWS", "Shopping & Cloud"),
    (("zoom.us", "zoomgov.com", "kahoot.it", "duolingo.com", "khanacademy.org", "wikipedia.org"), "Education & Calls", "Education"),
    (("cloudflare.com", "cloudflare.net", "akamai.net", "akamaized.net", "fastly.net"), "CDN Infrastructure", "System & Cloud"),
)

# Common multi-part public suffixes so root-domain rollups stay clean (e.g. bbc.co.uk)
MULTI_PART_TLDS = frozenset(
    {
        "co.uk",
        "org.uk",
        "ac.uk",
        "gov.uk",
        "com.au",
        "net.au",
        "co.jp",
        "co.nz",
        "com.br",
        "co.in",
        "co.za",
    }
)

# Build fast suffix lookup table from BLOCKABLE_SERVICES + PASSIVE_DOMAIN_SIGNATURES
_SUFFIX_LOOKUP: dict[str, tuple[str | None, str, str]] = {}
for _svc in BLOCKABLE_SERVICES:
    for _dom in _svc.domains:
        _SUFFIX_LOOKUP[_dom.lower()] = (_svc.id, _svc.name, _svc.category)

for _doms, _svc_name, _cat in PASSIVE_DOMAIN_SIGNATURES:
    for _dom in _doms:
        _clean = _dom.strip().lower()
        if _clean not in _SUFFIX_LOOKUP:
            _SUFFIX_LOOKUP[_clean] = (None, _svc_name, _cat)


def extract_root_domain(fqdn: str) -> str:
    """Collapse noisy CDN subdomains into a readable registrable root domain."""
    cleaned = fqdn.strip().lower().rstrip(".")
    if not cleaned or cleaned in ("localhost", "local") or ":" in cleaned:
        return cleaned or "unknown"
    parts = cleaned.split(".")
    if len(parts) <= 2:
        return cleaned
    last_two = f"{parts[-2]}.{parts[-1]}"
    if last_two in MULTI_PART_TLDS and len(parts) >= 3:
        return f"{parts[-3]}.{last_two}"
    return last_two


def classify_domain(fqdn: str) -> dict[str, str | None]:
    """
    Map a queried FQDN to (service_id, service_name, category, root_domain)
    using longest-suffix matching in O(labels) time.
    """
    cleaned = fqdn.strip().lower().rstrip(".")
    root = extract_root_domain(cleaned)
    if not cleaned:
        return {
            "service_id": None,
            "service_name": "Unknown",
            "category": "General Web",
            "root_domain": "unknown",
        }

    if cleaned.endswith((".arpa", ".local", ".lan", ".home", ".internal")):
        return {
            "service_id": None,
            "service_name": "Local Network DNS",
            "category": "System & Cloud",
            "root_domain": root,
        }

    parts = cleaned.split(".")
    for idx in range(len(parts)):
        candidate = ".".join(parts[idx:])
        match = _SUFFIX_LOOKUP.get(candidate)
        if match is not None:
            svc_id, svc_name, category = match
            return {
                "service_id": svc_id,
                "service_name": svc_name,
                "category": category,
                "root_domain": root,
            }

    return {
        "service_id": None,
        "service_name": root,
        "category": "General Web",
        "root_domain": root,
    }


def serialize_service_catalog() -> list[dict[str, Any]]:
    """Return catalog metadata for API/UI consumption."""
    return [
        {
            "id": svc.id,
            "name": svc.name,
            "category": svc.category,
            "description": svc.description,
            "domains": list(svc.domains),
            "group_name": svc.group_name,
            "recommended_for_kids": svc.recommended_for_kids,
        }
        for svc in BLOCKABLE_SERVICES
    ]
