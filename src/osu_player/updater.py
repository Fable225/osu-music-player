"""GitHub Releases update checker for osu! Music Player (zero external dependencies)."""
from __future__ import annotations

import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import List, Optional, Tuple

from . import __version__

GITHUB_REPO = "Fable225/osu-music-player"
GITHUB_RELEASES_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
GITHUB_LATEST_RELEASE_URL = f"https://github.com/{GITHUB_REPO}/releases/latest"
GITHUB_RELEASES_URL = f"https://github.com/{GITHUB_REPO}/releases"

_SEMVER_RE = re.compile(
    r"^[vV]?(?P<core>\d+(?:\.\d+)*)(?:-(?P<pre>[0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$"
)


@dataclass
class UpdateCheckResult:
    """Outcome of checking GitHub Releases for a newer version."""

    status: str  # "update_available" | "up_to_date" | "error"
    current_version: str
    latest_version: str = ""
    tag_name: str = ""
    release_name: str = ""
    release_notes: str = ""
    release_url: str = GITHUB_LATEST_RELEASE_URL
    published_at: str = ""
    error_message: str = ""

    @property
    def has_update(self) -> bool:
        return self.status == "update_available"


def normalize_version(version_str: str) -> str:
    s = (version_str or "").strip()
    if s.startswith(("v", "V")):
        s = s[1:].strip()
    return s


def parse_version(
    version_str: str,
) -> Optional[Tuple[Tuple[int, ...], int, Tuple[Tuple[int, object], ...]]]:
    """Parse a SemVer-like string into a comparable tuple.

    Returns (core_ints, stability_flag, prerelease_tokens) where:
      - stability_flag is 1 for stable releases and 0 for pre-releases
      - numeric pre-release parts sort before alphanumeric parts per SemVer 2.0.0
    """
    s = (version_str or "").strip()
    m = _SEMVER_RE.match(s)
    if not m:
        return None
    core = tuple(int(part) for part in m.group("core").split("."))
    pre_raw = m.group("pre")
    if not pre_raw:
        return (core, 1, ())
    pre_tokens: List[Tuple[int, object]] = []
    for tok in pre_raw.split("."):
        if tok.isdigit():
            pre_tokens.append((0, int(tok)))
        else:
            pre_tokens.append((1, tok.lower()))
    return (core, 0, tuple(pre_tokens))


def is_newer_version(latest: str, current: str) -> bool:
    """Return True strictly if `latest` represents a newer release than `current`."""
    p_latest = parse_version(latest)
    p_current = parse_version(current)
    if p_latest is None or p_current is None:
        return False

    c_lat, s_lat, pre_lat = p_latest
    c_cur, s_cur, pre_cur = p_current

    max_len = max(len(c_lat), len(c_cur))
    c_lat_pad = c_lat + (0,) * (max_len - len(c_lat))
    c_cur_pad = c_cur + (0,) * (max_len - len(c_cur))

    if c_lat_pad != c_cur_pad:
        return c_lat_pad > c_cur_pad
    if s_lat != s_cur:
        return s_lat > s_cur
    return pre_lat > pre_cur


def sanitize_release_url(url: str) -> str:
    """Allow only safe HTTPS GitHub links; fall back to the official Releases page."""
    raw = (url or "").strip()
    if raw.startswith("https://github.com/"):
        return raw
    return GITHUB_LATEST_RELEASE_URL


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _open_url(req: urllib.request.Request, timeout: float):
    if req.full_url.lower().startswith("https://"):
        ctx = ssl.create_default_context()
        return urllib.request.urlopen(req, timeout=timeout, context=ctx)
    return urllib.request.urlopen(req, timeout=timeout)


def _check_via_redirect(
    current_version: str,
    timeout: float,
    latest_page_url: str,
) -> Optional[UpdateCheckResult]:
    """Rate-limit-free fallback: inspect HTTP 302 Location of /releases/latest -> /releases/tag/<tag>."""
    if not latest_page_url:
        return None
    req = urllib.request.Request(
        latest_page_url,
        headers={"User-Agent": f"OsuMusicPlayer/{normalize_version(current_version)}"},
        method="HEAD",
    )
    handlers = [_NoRedirectHandler()]
    if latest_page_url.lower().startswith("https://"):
        handlers.append(urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    opener = urllib.request.build_opener(*handlers)

    location = ""
    try:
        with opener.open(req, timeout=timeout) as resp:
            location = resp.geturl() or ""
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308):
            location = e.headers.get("Location", "") if e.headers else ""
        else:
            return None
    except Exception:
        return None

    m = re.search(r"/releases/tag/([^/?#]+)", location)
    if not m:
        return None

    tag_name = urllib.parse.unquote(m.group(1)).strip()
    latest_ver = normalize_version(tag_name)
    cur_ver = normalize_version(current_version)
    if parse_version(latest_ver) is None:
        return None

    release_url = sanitize_release_url(location)
    status = "update_available" if is_newer_version(latest_ver, cur_ver) else "up_to_date"
    return UpdateCheckResult(
        status=status,
        current_version=cur_ver,
        latest_version=latest_ver,
        tag_name=tag_name,
        release_name=f"osu! Music Player {tag_name}",
        release_notes="",
        release_url=release_url,
        published_at="",
    )


def check_for_updates(
    current_version: str = __version__,
    timeout: float = 8.0,
    api_url: str = GITHUB_RELEASES_API,
    latest_page_url: str = GITHUB_LATEST_RELEASE_URL,
) -> UpdateCheckResult:
    """Query GitHub Releases for the latest stable version. Never raises."""
    cur_ver = normalize_version(current_version)
    req = urllib.request.Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"OsuMusicPlayer/{cur_ver}",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )

    try:
        with _open_url(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        data = json.loads(raw)
        if not isinstance(data, dict):
            return UpdateCheckResult(
                status="error",
                current_version=cur_ver,
                error_message="Unexpected response format from GitHub.",
            )
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return UpdateCheckResult(
                status="up_to_date",
                current_version=cur_ver,
                latest_version=cur_ver,
                tag_name=f"v{cur_ver}",
                release_url=GITHUB_RELEASES_URL,
            )
        if e.code in (403, 429):
            fallback = _check_via_redirect(cur_ver, timeout, latest_page_url)
            if fallback is not None:
                return fallback
        return UpdateCheckResult(
            status="error",
            current_version=cur_ver,
            error_message=f"HTTP {e.code}",
        )
    except urllib.error.URLError as e:
        reason = getattr(e, "reason", e)
        return UpdateCheckResult(
            status="error",
            current_version=cur_ver,
            error_message=str(reason),
        )
    except Exception as e:
        return UpdateCheckResult(
            status="error",
            current_version=cur_ver,
            error_message=str(e),
        )

    if data.get("draft") or data.get("prerelease"):
        return UpdateCheckResult(
            status="up_to_date",
            current_version=cur_ver,
            latest_version=cur_ver,
            tag_name=f"v{cur_ver}",
            release_url=GITHUB_RELEASES_URL,
        )

    tag_name = str(data.get("tag_name") or "").strip()
    latest_ver = normalize_version(tag_name)
    if not latest_ver or parse_version(latest_ver) is None:
        return UpdateCheckResult(
            status="error",
            current_version=cur_ver,
            error_message=f"Unrecognized release tag: {tag_name!r}",
        )

    release_name = str(data.get("name") or "").strip() or f"osu! Music Player {tag_name}"
    release_notes = str(data.get("body") or "").strip()
    release_url = sanitize_release_url(str(data.get("html_url") or ""))
    pub_raw = str(data.get("published_at") or "").strip()
    published_at = pub_raw[:10] if len(pub_raw) >= 10 else pub_raw

    status = "update_available" if is_newer_version(latest_ver, cur_ver) else "up_to_date"
    return UpdateCheckResult(
        status=status,
        current_version=cur_ver,
        latest_version=latest_ver,
        tag_name=tag_name,
        release_name=release_name,
        release_notes=release_notes,
        release_url=release_url,
        published_at=published_at,
    )
