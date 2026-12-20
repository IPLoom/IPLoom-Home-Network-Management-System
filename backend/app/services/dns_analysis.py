"""Lightweight stdlib-only DNS domain parsing, entropy, and categorization helpers."""

import math
from collections import Counter
from typing import Optional

# Common multi-part public suffixes (no external tldextract dependency needed on RPi)
_MULTI_PART_TLDS = frozenset({
    "co.uk", "org.uk", "ac.uk", "gov.uk", "me.uk", "net.uk",
    "com.au", "net.au", "org.au", "edu.au", "gov.au",
    "co.in", "net.in", "org.in", "ac.in", "gov.in", "nic.in",
    "co.jp", "ne.jp", "or.jp", "ac.jp", "go.jp",
    "com.br", "net.br", "org.br", "gov.br",
    "com.cn", "net.cn", "org.cn", "gov.cn",
    "com.mx", "com.sg", "com.hk", "com.tw", "com.tr", "com.my",
    "co.nz", "co.za", "co.kr", "co.id", "co.il", "co.th",
    "com.ar", "com.co", "com.pe", "com.ua", "com.vn", "com.ph",
    "eu.org", "github.io", "pages.dev", "workers.dev", "netlify.app",
    "vercel.app", "herokuapp.com", "appspot.com", "cloudfront.net",
    "amazonaws.com", "azurewebsites.net", "firebaseapp.com",
})

# Known public DoH / DoT bypass endpoints clients use to evade local DNS filtering
DOH_BYPASS_DOMAINS = frozenset({
    "dns.google",
    "dns.google.com",
    "dns64.dns.google",
    "cloudflare-dns.com",
    "mozilla.cloudflare-dns.com",
    "one.one.one.one",
    "1dot1dot1dot1.cloudflare-dns.com",
    "dns.quad9.net",
    "dns9.quad9.net",
    "dns10.quad9.net",
    "dns11.quad9.net",
    "doh.opendns.com",
    "dns.opendns.com",
    "doh.cleanbrowsing.org",
    "dns.nextdns.io",
    "doh.dns.apple.com",
    "mask.icloud.com",
    "mask-h2.icloud.com",
    "dns.adguard.com",
    "dns.adguard-dns.com",
    "dns.mullvad.net",
    "doh.mullvad.net",
    "dns.controld.com",
})

# Lightweight built-in category rules (checked against etld1 and full domain keywords)
_CATEGORY_ETLD1: dict[str, str] = {
    # Streaming & Media
    "netflix.com": "Streaming", "nflxvideo.net": "Streaming", "nflxso.net": "Streaming",
    "youtube.com": "Streaming", "googlevideo.com": "Streaming", "ytimg.com": "Streaming",
    "spotify.com": "Streaming", "scdn.co": "Streaming", "twitch.tv": "Streaming",
    "disneyplus.com": "Streaming", "hulu.com": "Streaming", "primevideo.com": "Streaming",
    "plex.tv": "Streaming", "plex.direct": "Streaming", "vimeo.com": "Streaming",
    # Social & Messaging
    "facebook.com": "Social", "fbcdn.net": "Social", "instagram.com": "Social",
    "whatsapp.net": "Social", "whatsapp.com": "Social", "tiktok.com": "Social",
    "tiktokcdn.com": "Social", "twitter.com": "Social", "x.com": "Social",
    "twimg.com": "Social", "reddit.com": "Social", "redd.it": "Social",
    "discord.com": "Social", "discordapp.com": "Social", "snapchat.com": "Social",
    "linkedin.com": "Social", "telegram.org": "Social", "signal.org": "Social",
    # Ads & Trackers
    "doubleclick.net": "Ads & Trackers", "googlesyndication.com": "Ads & Trackers",
    "googleadservices.com": "Ads & Trackers", "google-analytics.com": "Ads & Trackers",
    "googletagmanager.com": "Ads & Trackers", "adnxs.com": "Ads & Trackers",
    "criteo.com": "Ads & Trackers", "taboola.com": "Ads & Trackers",
    "outbrain.com": "Ads & Trackers", "scorecardresearch.com": "Ads & Trackers",
    "appsflyer.com": "Ads & Trackers", "adjust.com": "Ads & Trackers",
    "branch.io": "Ads & Trackers", "mixpanel.com": "Ads & Trackers",
    "segment.io": "Ads & Trackers", "amplitude.com": "Ads & Trackers",
    "hotjar.com": "Ads & Trackers", "clarity.ms": "Ads & Trackers",
    "braze.com": "Ads & Trackers", "unityads.unity3d.com": "Ads & Trackers",
    # Telemetry
    "telemetry.microsoft.com": "Telemetry", "vortex.data.microsoft.com": "Telemetry",
    "sentry.io": "Telemetry", "crashlytics.com": "Telemetry", "bugsnag.com": "Telemetry",
    "datadoghq.com": "Telemetry", "newrelic.com": "Telemetry",
    # Cloud & CDN
    "amazonaws.com": "Cloud & CDN", "cloudfront.net": "Cloud & CDN",
    "akamaiedge.net": "Cloud & CDN", "akamai.net": "Cloud & CDN",
    "fastly.net": "Cloud & CDN", "cloudflare.com": "Cloud & CDN",
    "cloudflare.net": "Cloud & CDN", "azure.com": "Cloud & CDN",
    "googleapis.com": "Cloud & CDN", "gstatic.com": "Cloud & CDN",
    "icloud.com": "Cloud & CDN", "apple-dns.net": "Cloud & CDN",
    # Gaming
    "steampowered.com": "Gaming", "steamcontent.com": "Gaming", "xboxlive.com": "Gaming",
    "playstation.net": "Gaming", "nintendo.net": "Gaming", "epicgames.com": "Gaming",
    "riotgames.com": "Gaming", "roblox.com": "Gaming",
}

_CATEGORY_SUBSTRINGS: tuple[tuple[str, str], ...] = (
    ("telemetry", "Telemetry"),
    ("metrics", "Telemetry"),
    ("analytics", "Ads & Trackers"),
    ("doubleclick", "Ads & Trackers"),
    ("adservice", "Ads & Trackers"),
    ("ads.", "Ads & Trackers"),
    ("ad.", "Ads & Trackers"),
    ("track.", "Ads & Trackers"),
    ("tracker", "Ads & Trackers"),
    ("beacon", "Telemetry"),
    ("crashlytics", "Telemetry"),
    ("diag", "Telemetry"),
    ("pool.ntp.org", "Infrastructure"),
    ("ntp.", "Infrastructure"),
    ("in-addr.arpa", "Local / PTR"),
    ("ip6.arpa", "Local / PTR"),
    (".local", "Local / PTR"),
    (".lan", "Local / PTR"),
)


def clean_domain(domain: Optional[str]) -> str:
    if not domain:
        return ""
    return domain.strip().lower().rstrip(".")


def extract_etld1(domain: Optional[str]) -> str:
    """Extract registered root domain (eTLD+1) without external dependencies."""
    d = clean_domain(domain)
    if not d:
        return ""
    parts = [p for p in d.split(".") if p]
    if len(parts) <= 2:
        return ".".join(parts)
    last_two = f"{parts[-2]}.{parts[-1]}"
    if last_two in _MULTI_PART_TLDS and len(parts) >= 3:
        return f"{parts[-3]}.{last_two}"
    return last_two


def compute_subdomain_depth(domain: Optional[str], etld1: Optional[str] = None) -> int:
    """Count labels strictly to the left of eTLD+1."""
    d = clean_domain(domain)
    if not d:
        return 0
    root = etld1 if etld1 is not None else extract_etld1(d)
    if not root or d == root:
        return 0
    if d.endswith("." + root):
        prefix = d[: -(len(root) + 1)]
        return len([p for p in prefix.split(".") if p])
    return max(0, len(d.split(".")) - 2)


def shannon_entropy(text: str) -> float:
    """Shannon entropy (bits/char) of a string; useful for DGA & DNS tunneling detection."""
    if not text:
        return 0.0
    counts = Counter(text)
    length = len(text)
    return -sum((c / length) * math.log2(c / length) for c in counts.values())


def leftmost_label(domain: Optional[str]) -> str:
    d = clean_domain(domain)
    if not d:
        return ""
    return d.split(".", 1)[0]


def is_doh_bypass_domain(domain: Optional[str]) -> bool:
    d = clean_domain(domain)
    if not d:
        return False
    if d in DOH_BYPASS_DOMAINS:
        return True
    etld = extract_etld1(d)
    return etld in DOH_BYPASS_DOMAINS


_RAW_ADGUARD_REASONS: dict[str, str] = {
    "notfilterednotfound": "General",
    "notfilteredwhitelist": "Allowlisted",
    "notfilterederror": "Error",
    "filteredblacklist": "Blocklist",
    "filteredblockedservice": "Blocked Service",
    "filteredsafebrowsing": "Safe Browsing",
    "filteredparental": "Parental Control",
    "filteredsafesearch": "Safe Search",
    "rewrite": "DNS Rewrite",
    "rewriteetc": "DNS Rewrite",
    "rewriteautoip": "DNS Rewrite",
}


def classify_domain_category(domain: Optional[str], fallback: Optional[str] = None, is_blocked: bool = False) -> str:
    """Return a clean human-readable category for a domain, never leaking raw AdGuard reason codes."""
    d = clean_domain(domain)
    if d:
        if is_doh_bypass_domain(d):
            return "DoH / DNS Bypass"
        if d in _CATEGORY_ETLD1:
            return _CATEGORY_ETLD1[d]
        etld = extract_etld1(d)
        if etld in _CATEGORY_ETLD1:
            return _CATEGORY_ETLD1[etld]
        for needle, cat in _CATEGORY_SUBSTRINGS:
            if needle in d:
                return cat

    if fallback:
        low = fallback.strip().lower()
        if low in _RAW_ADGUARD_REASONS:
            mapped = _RAW_ADGUARD_REASONS[low]
            # Never show "General" / "Allowlisted" for an actively blocked query
            if is_blocked and mapped in ("General", "Allowlisted"):
                return "Blocklist"
            return mapped
        if not low.isdigit():
            return fallback.strip()

    return "Blocklist" if is_blocked else "General"


def normalize_rcode(status: Optional[str]) -> str:
    """Normalize AdGuard status string to standard DNS rcode."""
    s = (status or "").strip().upper()
    if not s or s == "OK":
        return "NOERROR"
    for code in ("NOERROR", "NXDOMAIN", "SERVFAIL", "REFUSED", "FORMERR", "NOTIMP"):
        if code in s:
            return code
    return s


def normalize_client_proto(proto: Optional[str]) -> str:
    """Normalize AdGuard client_proto ('', 'doh', 'dot', 'doq', 'dnscrypt') to canonical label."""
    p = (proto or "").strip().lower()
    if not p:
        return "plain"
    if p in ("doh", "dot", "doq", "dnscrypt", "plain", "udp", "tcp"):
        return p
    return p
