import re
import secrets
import unicodedata

AVATAR_COLORS = ["#6366f1", "#0ea5e9", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#ec4899", "#14b8a6"]


def slugify(value: str, max_len: int = 48) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower()
    return (value or "org")[:max_len].strip("-") or "org"


def random_suffix(n: int = 4) -> str:
    return secrets.token_hex(n)[:n]


def avatar_color_for(seed: str) -> str:
    return AVATAR_COLORS[sum(map(ord, seed)) % len(AVATAR_COLORS)]
