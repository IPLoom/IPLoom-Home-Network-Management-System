"""Zero-dependency DNS domain → friendly app/category classifier."""

from typing import Dict, Optional, Tuple

# Ordered longest/most-specific suffix first where needed.
_APP_SUFFIXES: Tuple[Tuple[str, str, str], ...] = (
    # Video / Streaming
    ("googlevideo.com", "YouTube", "Streaming"),
    ("youtube.com", "YouTube", "Streaming"),
    ("youtu.be", "YouTube", "Streaming"),
    ("ytimg.com", "YouTube", "Streaming"),
    ("yt3.ggpht.com", "YouTube", "Streaming"),
    ("netflix.com", "Netflix", "Streaming"),
    ("netflix.net", "Netflix", "Streaming"),
    ("nflxvideo.net", "Netflix", "Streaming"),
    ("nflximg.net", "Netflix", "Streaming"),
    ("nflxext.com", "Netflix", "Streaming"),
    ("nflxso.net", "Netflix", "Streaming"),
    ("primevideo.com", "Prime Video", "Streaming"),
    ("aiv-cdn.net", "Prime Video", "Streaming"),
    ("disneyplus.com", "Disney+", "Streaming"),
    ("hotstar.com", "Hotstar", "Streaming"),
    ("jiocinema.com", "JioCinema", "Streaming"),
    ("sonyliv.com", "SonyLIV", "Streaming"),
    ("zee5.com", "ZEE5", "Streaming"),
    ("twitch.tv", "Twitch", "Streaming"),
    ("spotify.com", "Spotify", "Streaming"),
    ("scdn.co", "Spotify", "Streaming"),
    # Social & Messaging
    ("whatsapp.net", "WhatsApp", "Messaging"),
    ("whatsapp.com", "WhatsApp", "Messaging"),
    ("instagram.com", "Instagram", "Social"),
    ("cdninstagram.com", "Instagram", "Social"),
    ("facebook.com", "Facebook", "Social"),
    ("fbcdn.net", "Facebook", "Social"),
    ("tiktok.com", "TikTok", "Social"),
    ("twitter.com", "X / Twitter", "Social"),
    ("x.com", "X / Twitter", "Social"),
    ("twimg.com", "X / Twitter", "Social"),
    ("reddit.com", "Reddit", "Social"),
    ("redd.it", "Reddit", "Social"),
    ("discord.com", "Discord", "Messaging"),
    ("discordapp.com", "Discord", "Messaging"),
    ("telegram.org", "Telegram", "Messaging"),
    ("signal.org", "Signal", "Messaging"),
    ("snapchat.com", "Snapchat", "Social"),
    ("linkedin.com", "LinkedIn", "Social"),
    # Gaming
    ("steampowered.com", "Steam", "Gaming"),
    ("steamcommunity.com", "Steam", "Gaming"),
    ("steamcontent.com", "Steam", "Gaming"),
    ("epicgames.com", "Epic Games", "Gaming"),
    ("xboxlive.com", "Xbox", "Gaming"),
    ("playstation.net", "PlayStation", "Gaming"),
    ("nintendo.net", "Nintendo", "Gaming"),
    # Smart Home / IoT
    ("tuya.com", "Tuya IoT", "Smart Home"),
    ("tuyaeu.com", "Tuya IoT", "Smart Home"),
    ("tuyaus.com", "Tuya IoT", "Smart Home"),
    ("thethings.network", "The Things Network", "Smart Home"),
    ("meethue.com", "Philips Hue", "Smart Home"),
    ("tplinkcloud.com", "TP-Link", "Smart Home"),
    ("mi.com", "Xiaomi", "Smart Home"),
    ("xiaomi.com", "Xiaomi", "Smart Home"),
    ("amazonalexa.com", "Alexa", "Smart Home"),
    # Dev / Cloud
    ("github.com", "GitHub", "Developer"),
    ("githubusercontent.com", "GitHub", "Developer"),
    ("docker.com", "Docker", "Developer"),
    ("docker.io", "Docker", "Developer"),
    ("cloudflare.com", "Cloudflare", "Cloud"),
    ("cloudflare.net", "Cloudflare", "Cloud"),
    ("amazonaws.com", "AWS", "Cloud"),
    ("cloudfront.net", "AWS CloudFront", "Cloud"),
    ("akamaihd.net", "Akamai CDN", "Cloud"),
    ("akamaized.net", "Akamai CDN", "Cloud"),
    ("fastly.net", "Fastly CDN", "Cloud"),
    ("a2z.com", "Amazon", "Shopping"),
    ("amazon.com", "Amazon", "Shopping"),
    ("amazon.in", "Amazon", "Shopping"),
    ("media-amazon.com", "Amazon", "Shopping"),
    ("apple.com", "Apple", "OS & Cloud"),
    ("cdn-apple.com", "Apple", "OS & Cloud"),
    ("icloud.com", "Apple iCloud", "OS & Cloud"),
    ("icloud-content.com", "Apple iCloud", "OS & Cloud"),
    ("mzstatic.com", "Apple", "OS & Cloud"),
    ("microsoft.com", "Microsoft", "OS & Cloud"),
    ("microsoftonline.com", "Microsoft", "OS & Cloud"),
    ("windowsupdate.com", "Microsoft", "OS & Cloud"),
    ("live.com", "Microsoft", "OS & Cloud"),
    ("msedge.net", "Microsoft", "OS & Cloud"),
    ("office.com", "Microsoft 365", "Productivity"),
    ("office365.com", "Microsoft 365", "Productivity"),
    ("googleapis.com", "Google", "OS & Cloud"),
    ("googleusercontent.com", "Google", "OS & Cloud"),
    ("gvt1.com", "Google", "OS & Cloud"),
    ("gvt2.com", "Google", "OS & Cloud"),
    ("google.com", "Google", "OS & Cloud"),
    ("gstatic.com", "Google", "OS & Cloud"),
    ("gstatic.cn", "Google", "OS & Cloud"),
)


def classify_app(domain: str) -> Optional[Dict[str, str]]:
    """Return {'app': ..., 'category': ...} for a DNS domain, or None if unrecognized."""
    d = (domain or "").strip().lower().rstrip(".")
    if not d:
        return None
    for suffix, app, category in _APP_SUFFIXES:
        if d == suffix or d.endswith("." + suffix):
            return {"app": app, "category": category}
    return None
