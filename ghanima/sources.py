"""Live offer discovery for the Epic Games Store and Steam.

Only real limited-time promotions that bring the final price to zero are
returned. Permanently free titles and ordinary discounts are ignored.
"""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import concurrent.futures
import email.utils
import html
import json
import logging
import math
import random
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any

from .util import ensure_utc, iso_z, parse_utc
from .adapters import scan_adapters

LOGGER = logging.getLogger(__name__)

EPIC_API = (
    "https://store-site-backend-static-ipv4.ak.epicgames.com/freeGamesPromotions"
    "?locale=ar&country=US&allowCountries=US"
)
STEAM_SEARCH = "https://store.steampowered.com/search/results/"
STEAM_DETAILS = "https://store.steampowered.com/api/appdetails"
STEAM_BASE = "https://store.steampowered.com"
EPIC_FREE_PAGE = "https://store.epicgames.com/ar/free-games"

SOURCE_LABELS = {"epic": "Epic Games", "steam": "Steam"}

# Per-store retry policies for the Python fetchers. Epic's backend is slower
# and rate-limits harder; Steam's search is cheaper. Retries only apply to
# transient failures (429/5xx, timeouts, connection errors, truncated JSON).
_EPIC_POLICY = {"retries": 2, "base_s": 1.0, "max_s": 12.0, "jitter": 0.35}
_STEAM_SEARCH_POLICY = {"retries": 2, "base_s": 0.8, "max_s": 8.0, "jitter": 0.35}
_DEFAULT_RETRY_POLICY = {"retries": 1, "base_s": 0.8, "max_s": 6.0, "jitter": 0.35}
_TRANSIENT_HTTP_CODES = (429, 500, 502, 503, 504)
_RETRY_AFTER_CAP_S = 120.0

TYPE_LABELS = {
    "game": "لعبة",
    "bundle": "حزمة",
    "dlc": "إضافة",
    "addon": "إضافة",
    "music": "موسيقى",
    "demo": "تجربة",
    "video": "فيديو",
    "series": "سلسلة",
    "episode": "حلقة",
    "mod": "تعديل",
    "other": "عرض",
}

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Ghanima/2.0"
)
_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "application/json,text/html;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

_ROW_RE = re.compile(
    r'<a\b[^>]*class="[^"]*\bsearch_result_row\b[^"]*"[^>]*>.*?</a>',
    re.DOTALL | re.IGNORECASE,
)


class SourceError(RuntimeError):
    """A store could not be read or returned unusable data."""


def _new_stats() -> dict[str, Any]:
    return {
        "attempts": 0,
        "retries": 0,
        "http_status": None,
        "error_code": None,
        "retry_after_s": None,
    }


def _parse_retry_after(value: Any) -> float | None:
    """Seconds requested by a Retry-After header (delta-seconds or HTTP-date)."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return max(0.0, min(float(text), _RETRY_AFTER_CAP_S))
    except ValueError:
        pass
    try:
        parsed = email.utils.parsedate_to_datetime(text)
    except (TypeError, ValueError, IndexError, OverflowError):
        return None
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    delay = (parsed - datetime.now(timezone.utc)).total_seconds()
    return max(0.0, min(delay, _RETRY_AFTER_CAP_S))


def _retry_delay(policy: dict[str, Any], attempt: int, retry_after: float | None) -> float:
    """Capped exponential backoff with jitter, honoring Retry-After when longer."""
    base = float(policy.get("base_s") or 0.8)
    cap = float(policy.get("max_s") or 6.0)
    if retry_after is not None:
        delay = max(retry_after, base)
    else:
        delay = min(cap, base * (2 ** attempt))
    jitter = float(policy.get("jitter") or 0.0)
    if jitter > 0:
        delay += random.uniform(0.0, jitter * delay)
    return round(max(0.0, delay), 3)


def _error_code_for(exc: BaseException) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code == 429:
            return "rate_limited"
        return "http_client" if 400 <= exc.code < 500 else "http_server"
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "timeout"
    if isinstance(exc, urllib.error.URLError):
        reason = getattr(exc, "reason", None)
        if isinstance(reason, (TimeoutError, socket.timeout)):
            return "timeout"
        return "network"
    if isinstance(exc, json.JSONDecodeError):
        return "invalid_response"
    if isinstance(exc, SourceError):
        return "invalid_response"
    return "unknown_error"


def _stats_fields(stats: dict[str, Any], exc: BaseException | None = None) -> dict[str, Any]:
    """Structured retry/health fields attached to every fetch result."""
    http_status = stats.get("http_status")
    error_code = stats.get("error_code")
    if exc is not None:
        if http_status is None and isinstance(exc, urllib.error.HTTPError):
            http_status = int(exc.code)
        if not error_code:
            error_code = _error_code_for(exc)
    return {
        "attempts": max(1, int(stats.get("attempts") or 0)) if exc is None else int(stats.get("attempts") or 1),
        "retries": int(stats.get("retries") or 0),
        "error_code": None if exc is None else (error_code or "unknown_error"),
        "http_status": http_status,
        "retry_after_s": None if exc is None else stats.get("retry_after_s"),
    }


def _friendly_error(exc: BaseException) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code == 429:
            return "المتجر طلب الانتظار قليلاً (طلبات كثيرة)"
        return f"المتجر رد بخطأ ({exc.code})"
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "انتهت مهلة الاتصال بالمتجر"
    if isinstance(exc, urllib.error.URLError):
        reason = getattr(exc, "reason", None)
        if isinstance(reason, (TimeoutError, socket.timeout)):
            return "انتهت مهلة الاتصال بالمتجر"
        return "تعذر الاتصال بالمتجر"
    if isinstance(exc, SourceError):
        return str(exc)
    return "تعذر قراءة بيانات المتجر"


def _get_json(
    url: str,
    timeout: float = 15,
    retries: int | None = None,
    *,
    stats: dict[str, Any] | None = None,
    policy: dict[str, Any] | None = None,
    sleep: Any = None,
) -> Any:
    """GET JSON with transient-only retries, Retry-After and jittered backoff.

    ``stats`` (if given) is filled in place with attempts, retries, the last
    HTTP status, an error code and any Retry-After value so the caller can
    expose real health data instead of guessing.
    """
    active = dict(_DEFAULT_RETRY_POLICY)
    if policy:
        active.update(policy)
    max_retries = active["retries"] if retries is None else max(0, int(retries))
    tracker = stats if stats is not None else {}
    pause = sleep or time.sleep
    last_exc: BaseException | None = None

    def note_retry(attempt: int, retry_after: float | None) -> None:
        tracker["retries"] = int(tracker.get("retries") or 0) + 1
        pause(_retry_delay(active, attempt, retry_after))

    for attempt in range(max_retries + 1):
        tracker["attempts"] = int(tracker.get("attempts") or 0) + 1
        try:
            request = urllib.request.Request(url, headers=_HEADERS)
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read()
                charset = response.headers.get_content_charset() or "utf-8"
            return json.loads(raw.decode(charset, errors="replace"))
        except urllib.error.HTTPError as exc:
            last_exc = exc
            tracker["http_status"] = int(exc.code)
            retry_after = _parse_retry_after(
                exc.headers.get("Retry-After") if exc.headers else None
            )
            tracker["retry_after_s"] = (
                int(math.ceil(retry_after)) if retry_after is not None else None
            )
            if exc.code in _TRANSIENT_HTTP_CODES:
                tracker["error_code"] = "rate_limited" if exc.code == 429 else "http_server"
            else:
                tracker["error_code"] = "http_client" if 400 <= exc.code < 500 else "http_server"
            if exc.code in _TRANSIENT_HTTP_CODES and attempt < max_retries:
                note_retry(attempt, retry_after)
                continue
            raise
        except (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError) as exc:
            last_exc = exc
            reason = getattr(exc, "reason", None)
            tracker["error_code"] = (
                "timeout"
                if isinstance(exc, (TimeoutError, socket.timeout))
                or isinstance(reason, (TimeoutError, socket.timeout))
                else "network"
            )
            if attempt < max_retries:
                note_retry(attempt, None)
                continue
            raise
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            last_exc = exc
            tracker["error_code"] = "invalid_response"
            if attempt < max_retries:
                note_retry(attempt, None)
                continue
            raise SourceError("استجابة المتجر غير صالحة") from exc
    if last_exc is not None:
        raise last_exc
    raise SourceError("تعذر الاتصال بالمتجر")


def clean_text(value: Any, limit: int = 360, tidy_punctuation: bool = False) -> str:
    """Turn store HTML/description into a single safe display line."""
    if value is None:
        return ""
    text = str(value)
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    if tidy_punctuation:
        # Some store descriptions lose the space after a sentence when markup
        # is stripped ("game.All Aboard"). Put it back for readable cards.
        text = re.sub(r"([.!?;])(?=[A-Za-z\u0600-\u06FF‘’“\"(])", r"\1 ", text)
        text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def description_text(value: Any, limit: int = 360) -> str:
    """Keep a short, clean card description (at most two sentences)."""
    text = clean_text(value, limit=2000, tidy_punctuation=True)
    if not text:
        return ""
    sentences = re.split(r"(?<=[.!?])\s+", text)
    if len(sentences) > 2:
        text = " ".join(sentences[:2]).strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def _to_price(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    match = re.search(r"-?\d[\d,]*(?:\.\d+)?", str(value))
    if not match:
        return None
    try:
        return float(match.group(0).replace(",", ""))
    except ValueError:
        return None


def _https_or_none(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    value = value.strip()
    if value.startswith("https://") or value.startswith("http://"):
        return value
    return None


def _epic_slug_value(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    slug = value.strip().strip("/")
    if slug.lower() in {"", "[]", "null", "none"}:
        return ""
    return slug


def _epic_store_url(element: dict[str, Any]) -> str:
    """Find a product page URL, falling back to Epic's free games hub."""
    slugs: list[str] = []
    product_slug = _epic_slug_value(element.get("productSlug"))
    if product_slug:
        slugs.append(product_slug)
    catalog_ns = element.get("catalogNs") or {}
    for mapping in list(catalog_ns.get("mappings") or []) + list(
        element.get("offerMappings") or []
    ):
        if isinstance(mapping, dict):
            slug = _epic_slug_value(
                mapping.get("pageSlug") or mapping.get("slug") or mapping.get("productSlug")
            )
            if slug and slug not in slugs:
                slugs.append(slug)
    for slug in slugs:
        if slug.lower() in {"home", "free-games", "store"}:
            continue
        return "https://store.epicgames.com/ar/p/" + urllib.parse.quote(slug, safe="-_.~")
    url_slug = _epic_slug_value(element.get("urlSlug"))
    if url_slug and not url_slug.lower().startswith(("holidaysale-", "mystery")):
        return "https://store.epicgames.com/ar/p/" + urllib.parse.quote(
            url_slug, safe="-_.~"
        )
    return EPIC_FREE_PAGE


def _epic_image(element: dict[str, Any]) -> str | None:
    images = element.get("keyImages") or []
    priority = {
        "OfferImageWide": 0,
        "DieselStoreFrontWide": 1,
        "OfferImageTall": 2,
        "DieselStoreFrontTall": 3,
        "Thumbnail": 4,
    }
    ranked: list[tuple[int, int, str]] = []
    for index, image in enumerate(images):
        if not isinstance(image, dict):
            continue
        url = _https_or_none(image.get("url"))
        if not url:
            continue
        ranked.append((priority.get(str(image.get("type")), 9), index, url))
    if not ranked:
        return None
    ranked.sort()
    return ranked[0][2]


def _epic_type(element: dict[str, Any]) -> str:
    raw = str(element.get("offerType") or "").strip().upper()
    # Epic's free-games feed reports ordinary giveaways (including mystery
    # games) as OTHERS, so treat those as games unless a bundle/add-on is named.
    if raw in {"GAME", "BASE_GAME", "OTHERS", ""}:
        return "game"
    if raw.startswith("BUNDLE"):
        return "bundle"
    if raw in {"ADD_ON", "ADDON", "DLC"}:
        return "dlc"
    return "other"


def _epic_windows(element: dict[str, Any]) -> list[dict[str, Any]]:
    promotions = element.get("promotions") or {}
    windows: list[dict[str, Any]] = []
    for key in ("promotionalOffers", "upcomingPromotionalOffers"):
        for group in promotions.get(key) or []:
            if not isinstance(group, dict):
                continue
            for window in group.get("promotionalOffers") or []:
                if isinstance(window, dict):
                    windows.append(window)
    return windows


def _time_bounds(window: dict[str, Any]) -> tuple[datetime | None, datetime | None]:
    return parse_utc(window.get("startDate")), parse_utc(window.get("endDate"))


def _epic_record(
    element: dict[str, Any],
    window: dict[str, Any],
    *,
    now_iso: str,
    upcoming: bool,
) -> dict[str, Any] | None:
    title = clean_text(element.get("title"), 160) or "عرض Epic Games"
    raw_description = description_text(element.get("description"))
    if upcoming:
        description = (
            "عرض قادم على Epic Games Store — سنضيفه تلقائياً إلى مكتبتك عند إتاحته."
        )
    elif len(raw_description) < 3 or raw_description.casefold() == title.casefold():
        description = "لعبة مدفوعة أصبحت مجانية لفترة محدودة على Epic Games Store."
    else:
        description = raw_description

    price = (element.get("price") or {}).get("totalPrice") or {}
    original_cents = price.get("originalPrice") or 0
    old_price: float | None = None
    try:
        if float(original_cents) > 0:
            old_price = round(float(original_cents) / 100.0, 2)
    except (TypeError, ValueError):
        old_price = None

    start, end = _time_bounds(window)
    offer_type = _epic_type(element)
    slug_id = _epic_slug_value(element.get("id")) or _epic_slug_value(
        element.get("productSlug")
    )
    if not slug_id:
        return None
    return {
        "id": f"epic:{slug_id}",
        "source": "epic",
        "source_name": SOURCE_LABELS["epic"],
        "source_id": slug_id,
        "title": title,
        "description": description,
        "url": None if upcoming else _epic_store_url(element),
        "image": _epic_image(element),
        "offer_type": offer_type,
        "type_label": TYPE_LABELS.get(offer_type, "عرض"),
        "developer": None,
        "old_price": old_price,
        "currency": "USD",
        "discount_percent": 100,
        "starts_at": iso_z(start) if start else None,
        "ends_at": iso_z(end) if end else None,
        "upcoming": upcoming,
        "fetched_at": now_iso,
    }


def fetch_epic(now: datetime | None = None, timeout: float = 15) -> dict[str, Any]:
    """Fetch current and upcoming Epic giveaways."""
    started = time.perf_counter()
    current = ensure_utc(now)
    fetched_at = iso_z(current)
    stats = _new_stats()
    try:
        payload = _get_json(EPIC_API, timeout=timeout, stats=stats, policy=_EPIC_POLICY)
        elements = (
            ((payload.get("data") or {}).get("Catalog") or {})
            .get("searchStore", {})
            .get("elements")
            or []
        )
        if not isinstance(elements, list):
            raise SourceError("استجابة Epic غير متوقعة")
        offers: list[dict[str, Any]] = []
        upcoming_offers: list[dict[str, Any]] = []
        seen_active: set[str] = set()
        seen_upcoming: set[str] = set()
        for element in elements:
            if not isinstance(element, dict):
                continue
            price = (element.get("price") or {}).get("totalPrice") or {}
            try:
                final_price = float(price.get("discountPrice") or 0)
            except (TypeError, ValueError):
                final_price = 1.0
            if final_price != 0:
                continue

            active_windows: list[tuple[datetime, datetime, dict[str, Any]]] = []
            future_windows: list[tuple[datetime, dict[str, Any]]] = []
            for window in _epic_windows(element):
                start, end = _time_bounds(window)
                if start and end and start <= current < end:
                    active_windows.append((start, end, window))
                elif start and start > current:
                    future_windows.append((start, window))
            if active_windows:
                # If several windows overlap, show the one that lasts longest.
                active_windows.sort(key=lambda item: item[1], reverse=True)
                record = _epic_record(
                    element,
                    active_windows[0][2],
                    now_iso=fetched_at,
                    upcoming=False,
                )
                if record and record["id"] not in seen_active:
                    offers.append(record)
                    seen_active.add(record["id"])
            elif future_windows:
                future_windows.sort(key=lambda item: item[0])
                record = _epic_record(
                    element,
                    future_windows[0][1],
                    now_iso=fetched_at,
                    upcoming=True,
                )
                if record and record["id"] not in seen_upcoming:
                    upcoming_offers.append(record)
                    seen_upcoming.add(record["id"])
        offers.sort(key=lambda item: item.get("ends_at") or "9999")
        upcoming_offers.sort(key=lambda item: item.get("starts_at") or "9999")
        return {
            "source": "epic",
            "ok": True,
            "error": None,
            "offers": offers,
            "upcoming": upcoming_offers,
            "count": len(offers),
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
            **_stats_fields(stats),
        }
    except Exception as exc:  # one store must never break the whole scan
        LOGGER.warning("Epic fetch failed: %s", exc, exc_info=True)
        return {
            "source": "epic",
            "ok": False,
            "error": _friendly_error(exc),
            "offers": [],
            "upcoming": [],
            "count": 0,
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
            **_stats_fields(stats, exc),
        }


def _class_text(block: str, css_class: str) -> str:
    pattern = re.compile(
        r'<[^>]*\bclass="[^"]*\b'
        + re.escape(css_class)
        + r'\b[^"]*"[^>]*>(.*?)</(?:span|div)>',
        re.DOTALL | re.IGNORECASE,
    )
    match = pattern.search(block)
    if not match:
        return ""
    return clean_text(match.group(1), 300)


def _parse_steam_search_rows(results_html: str) -> list[dict[str, Any]]:
    """Extract genuine 100%-off promotions from Steam's search HTML."""
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for match in _ROW_RE.finditer(results_html or ""):
        block = match.group(0)
        anchor = re.match(r"<a\b[^>]*>", block, re.DOTALL | re.IGNORECASE)
        anchor_html = anchor.group(0) if anchor else block[:1200]
        appid_match = re.search(r'data-ds-appid="([^"]+)"', anchor_html)
        if not appid_match:
            continue
        appid = html.unescape(appid_match.group(1)).strip()
        if not appid or appid in seen:
            continue
        href_match = re.search(r'href="([^"]+)"', anchor_html)
        href = html.unescape(href_match.group(1)) if href_match else ""
        title = _class_text(block, "title")
        original_text = _class_text(block, "discount_original_price")
        final_text = _class_text(block, "discount_final_price")
        pct_text = _class_text(block, "discount_pct")
        original = _to_price(original_text)
        final = 0.0 if "free" in final_text.casefold() else _to_price(final_text)
        pct_match = re.search(r"(\d+)", pct_text)
        percent = int(pct_match.group(1)) if pct_match else None
        if not title or original is None or original <= 0 or final != 0.0:
            continue
        if percent is not None and percent < 100:
            continue
        image_match = re.search(r'<img[^>]+src="([^"]+)"', block, re.IGNORECASE)
        image = html.unescape(image_match.group(1)) if image_match else None
        if not href:
            href = f"{STEAM_BASE}/app/{appid}/"
        else:
            href = urllib.parse.urljoin(STEAM_BASE + "/", href)
            parsed = urllib.parse.urlsplit(href)
            href = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))
        seen.add(appid)
        rows.append(
            {
                "appid": appid,
                "title": title,
                "url": href,
                "image": _https_or_none(image),
                "old_price": round(original, 2),
                "discount_percent": percent or 100,
            }
        )
    return rows


def _steam_details(appid: str, timeout: float) -> dict[str, Any]:
    if not appid.isdigit():
        return {}
    query = urllib.parse.urlencode({"appids": appid, "cc": "us", "l": "arabic"})
    try:
        payload = _get_json(f"{STEAM_DETAILS}?{query}", timeout=timeout, retries=0)
    except Exception as exc:
        LOGGER.info("Steam details unavailable for %s: %s", appid, exc)
        return {}
    if not isinstance(payload, dict):
        return {}
    entry = payload.get(appid) or {}
    if not isinstance(entry, dict) or not entry.get("success"):
        return {}
    data = entry.get("data")
    return data if isinstance(data, dict) else {}


def _guess_steam_type(row: dict[str, Any]) -> str:
    title = str(row.get("title") or "").casefold()
    if "soundtrack" in title or "music" in title:
        return "music"
    if "demo" in title:
        return "demo"
    if any(word in title for word in (" dlc", "pack", "expansion", "skin", "bundle")):
        return "dlc"
    return "game"


def _steam_record(row: dict[str, Any], details: dict[str, Any], fetched_at: str) -> dict[str, Any]:
    raw_type = str(details.get("type") or "").strip().lower()
    if raw_type in {"advertising", "hardware"}:
        raw_type = ""
    if not raw_type:
        raw_type = _guess_steam_type(row)
    if raw_type == "addon":
        raw_type = "dlc"
    offer_type = raw_type if raw_type in TYPE_LABELS else "other"
    title = clean_text(details.get("name") or row.get("title"), 160) or "عرض Steam"
    raw_description = description_text(details.get("short_description"))
    description = raw_description or (
        "خصم 100% على Steam لفترة محدودة — أضفها إلى حسابك قبل أن ينتهي العرض."
    )
    developers = details.get("developers") or []
    developer = ", ".join(str(item) for item in developers[:2]) if developers else None
    header_image = _https_or_none(details.get("header_image"))
    image = header_image or row.get("image")
    return {
        "id": f"steam:{row['appid']}",
        "source": "steam",
        "source_name": SOURCE_LABELS["steam"],
        "source_id": row["appid"],
        "title": title,
        "description": description,
        "url": row["url"],
        "image": image,
        "offer_type": offer_type,
        "type_label": TYPE_LABELS.get(offer_type, "عرض"),
        "developer": developer,
        "old_price": row.get("old_price"),
        "currency": "USD",
        "discount_percent": 100,
        "starts_at": None,
        "ends_at": None,
        "upcoming": False,
        "fetched_at": fetched_at,
    }


def _search_steam_rows(timeout: float, stats: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    time_remaining = max(4.0, timeout)
    for page in range(4):
        query = urllib.parse.urlencode(
            {
                "query": "",
                "start": page * 100,
                "count": 100,
                "maxprice": "free",
                "specials": 1,
                "infinite": 1,
                "cc": "us",
                "l": "english",
                "json": 1,
            }
        )
        payload = _get_json(
            f"{STEAM_SEARCH}?{query}",
            timeout=time_remaining,
            stats=stats,
            policy=_STEAM_SEARCH_POLICY,
        )
        if not isinstance(payload, dict) or not payload.get("success"):
            raise SourceError("استجابة Steam غير متوقعة")
        page_rows = _parse_steam_search_rows(str(payload.get("results_html") or ""))
        for row in page_rows:
            if row["appid"] not in seen:
                seen.add(row["appid"])
                rows.append(row)
        total = int(payload.get("total_count") or 0)
        if not page_rows or len(rows) >= total or len(rows) >= 60:
            break
    return rows[:60]


def fetch_steam(now: datetime | None = None, timeout: float = 15) -> dict[str, Any]:
    """Fetch Steam limited-time 100%-off promotions and enrich their details."""
    started = time.perf_counter()
    current = ensure_utc(now)
    fetched_at = iso_z(current)
    stats = _new_stats()
    try:
        rows = _search_steam_rows(timeout, stats)
        details_by_appid: dict[str, dict[str, Any]] = {}
        if rows:
            detail_timeout = max(5.0, min(timeout, 10.0))
            with concurrent.futures.ThreadPoolExecutor(
                max_workers=min(4, len(rows)), thread_name_prefix="ghanima-steam"
            ) as pool:
                future_map = {
                    pool.submit(_steam_details, row["appid"], detail_timeout): row["appid"]
                    for row in rows
                }
                for future in concurrent.futures.as_completed(future_map):
                    appid = future_map[future]
                    try:
                        details_by_appid[appid] = future.result() or {}
                    except Exception as exc:
                        LOGGER.info("Steam detail worker failed for %s: %s", appid, exc)
                        details_by_appid[appid] = {}
        offers: list[dict[str, Any]] = []
        for row in rows:
            record = _steam_record(row, details_by_appid.get(row["appid"]) or {}, fetched_at)
            offers.append(record)
        offers.sort(key=lambda item: item["title"].casefold())
        return {
            "source": "steam",
            "ok": True,
            "error": None,
            "offers": offers,
            "upcoming": [],
            "count": len(offers),
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
            **_stats_fields(stats),
        }
    except Exception as exc:
        LOGGER.warning("Steam fetch failed: %s", exc, exc_info=True)
        return {
            "source": "steam",
            "ok": False,
            "error": _friendly_error(exc),
            "offers": [],
            "upcoming": [],
            "count": 0,
            "elapsed_ms": int((time.perf_counter() - started) * 1000),
            **_stats_fields(stats, exc),
        }


def fetch_all(now: datetime | None = None, timeout: float = 15) -> dict[str, Any]:
    """Scan both stores concurrently, isolating failures per store."""
    started = time.perf_counter()
    current = ensure_utc(now)
    fetched_at = iso_z(current)
    results: list[dict[str, Any]] = []
    store_adapters = scan_adapters()
    with concurrent.futures.ThreadPoolExecutor(
        max_workers=max(1, len(store_adapters)), thread_name_prefix="ghanima-source"
    ) as pool:
        future_map = {
            pool.submit(item.discover, current, timeout): item.info.key
            for item in store_adapters
        }
        for future in concurrent.futures.as_completed(future_map):
            source = future_map[future]
            try:
                results.append(future.result())
            except Exception as exc:
                LOGGER.exception("Unexpected %s source failure", source)
                results.append(
                    {
                        "source": source,
                        "ok": False,
                        "error": "تعذر قراءة بيانات المتجر",
                        "offers": [],
                        "upcoming": [],
                        "count": 0,
                        "elapsed_ms": 0,
                        "attempts": 1,
                        "retries": 0,
                        "error_code": "unexpected_error",
                        "http_status": None,
                        "retry_after_s": None,
                    }
                )
    order = {item.info.key: index for index, item in enumerate(store_adapters)}
    results.sort(key=lambda item: order.get(item["source"], 9))
    offers: list[dict[str, Any]] = []
    upcoming: list[dict[str, Any]] = []
    sources: dict[str, dict[str, Any]] = {}
    for result in results:
        offers.extend(result["offers"])
        upcoming.extend(result["upcoming"])
        sources[result["source"]] = {
            "ok": bool(result["ok"]),
            "count": int(result.get("count") or 0),
            "error": result.get("error"),
            "elapsed_ms": int(result.get("elapsed_ms") or 0),
            "attempts": int(result.get("attempts") or 1),
            "retries": int(result.get("retries") or 0),
            "error_code": result.get("error_code"),
            "http_status": result.get("http_status"),
            "retry_after_s": result.get("retry_after_s"),
        }
    return {
        "offers": offers,
        "upcoming": upcoming,
        "sources": sources,
        "fetched_at": fetched_at,
        "duration_ms": int((time.perf_counter() - started) * 1000),
    }
