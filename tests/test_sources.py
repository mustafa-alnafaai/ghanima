# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only
from __future__ import annotations

import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ghanima import sources  # noqa: E402


def _window(start: str, end: str, percent: int = 100) -> dict:
    return {
        "promotionalOffers": [
            {
                "promotionalOffers": [
                    {
                        "startDate": start,
                        "endDate": end,
                        "discountSetting": {
                            "discountType": "PERCENTAGE",
                            "discountPercentage": percent,
                        },
                    }
                ]
            }
        ]
    }


def _steam_row(
    appid: str,
    title: str,
    original: str,
    final: str,
    pct: str,
    *,
    image: str = "https://shared.example/capsule.jpg",
) -> str:
    return (
        f'<a href="https://store.steampowered.com/app/{appid}/Some_Game/?snr=1_7_7" '
        f'data-ds-appid="{appid}" class="search_result_row ds_collapse_flag">'
        f'<img src="{image}">'
        f'<span class="title">{title}</span>'
        f'<div class="discount_original_price">{original}</div>'
        f'<div class="discount_final_price">{final}</div>'
        f'<div class="discount_pct">{pct}</div>'
        "</a>"
    )


class SourceParsingTests(unittest.TestCase):
    def test_epic_separates_active_upcoming_and_ignores_non_free(self) -> None:
        active = {
            "id": "active-1",
            "title": "A Good Game",
            "description": "A <b>great</b> game.<br>Second sentence.",
            "offerType": "OTHERS",
            "productSlug": "a-good-game-abc",
            "keyImages": [
                {"type": "OfferImageTall", "url": "https://cdn.example/tall.png"},
                {"type": "OfferImageWide", "url": "https://cdn.example/wide.png"},
            ],
            "price": {
                "totalPrice": {
                    "discountPrice": 0,
                    "originalPrice": 1999,
                    "currencyCode": "USD",
                }
            },
            "promotions": _window("2026-12-01T16:00:00.000Z", "2026-12-08T16:00:00.000Z"),
        }
        upcoming = {
            "id": "upcoming-1",
            "title": "Mystery Game",
            "description": "Mystery Game",
            "offerType": "OTHERS",
            "productSlug": "[]",
            "keyImages": [
                {"type": "OfferImageWide", "url": "https://cdn.example/mystery.jpg"}
            ],
            "price": {"totalPrice": {"discountPrice": 0, "originalPrice": 0}},
            "promotions": {
                "upcomingPromotionalOffers": _window(
                    "2026-12-08T16:00:00.000Z", "2026-12-15T16:00:00.000Z"
                )["promotionalOffers"]
            },
        }
        paid_discount = {
            "id": "paid-1",
            "title": "Half Price Game",
            "offerType": "GAME",
            "productSlug": "half-price",
            "price": {"totalPrice": {"discountPrice": 500, "originalPrice": 999}},
            "promotions": _window(
                "2026-12-01T00:00:00Z", "2026-12-10T00:00:00Z", percent=50
            ),
        }
        permanent_free = {
            "id": "permanent-1",
            "title": "Always Free",
            "offerType": "GAME",
            "productSlug": "always-free",
            "price": {"totalPrice": {"discountPrice": 0, "originalPrice": 0}},
            "promotions": None,
        }
        payload = {
            "data": {
                "Catalog": {
                    "searchStore": {
                        "elements": [active, upcoming, paid_discount, permanent_free]
                    }
                }
            }
        }
        now = datetime(2026, 12, 5, 12, tzinfo=timezone.utc)
        with mock.patch.object(sources, "_get_json", return_value=payload):
            result = sources.fetch_epic(now=now)
        self.assertTrue(result["ok"])
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["error"], None)
        offer = result["offers"][0]
        self.assertEqual(offer["id"], "epic:active-1")
        self.assertEqual(offer["title"], "A Good Game")
        self.assertEqual(offer["offer_type"], "game")
        self.assertEqual(offer["type_label"], "لعبة")
        self.assertEqual(offer["old_price"], 19.99)
        self.assertEqual(offer["ends_at"], "2026-12-08T16:00:00Z")
        self.assertEqual(offer["image"], "https://cdn.example/wide.png")
        self.assertEqual(offer["url"], "https://store.epicgames.com/ar/p/a-good-game-abc")
        self.assertIn("A great game. Second sentence.", offer["description"])
        self.assertEqual(len(result["upcoming"]), 1)
        self.assertEqual(result["upcoming"][0]["id"], "epic:upcoming-1")
        self.assertIsNone(result["upcoming"][0]["url"])
        self.assertEqual(result["upcoming"][0]["starts_at"], "2026-12-08T16:00:00Z")

    def test_epic_reports_network_failure_without_raising(self) -> None:
        with mock.patch.object(sources, "_get_json", side_effect=TimeoutError()):
            result = sources.fetch_epic(now=datetime(2026, 12, 5, tzinfo=timezone.utc))
        self.assertFalse(result["ok"])
        self.assertEqual(result["offers"], [])
        self.assertEqual(result["error"], "انتهت مهلة الاتصال بالمتجر")

    def test_steam_parser_keeps_only_real_100_percent_offers(self) -> None:
        html = "".join(
            [
                _steam_row("101", "Free &amp; Great", "$24.00", "$0.00", "-100%"),
                _steam_row("102", "Half Price", "$10.00", "$5.00", "-50%"),
                _steam_row("103", "Always Free", "$0.00", "Free", ""),
                _steam_row("104", "Almost Free", "$4.00", "$0.00", "-99%"),
            ]
        )
        rows = sources._parse_steam_search_rows(html)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["appid"], "101")
        self.assertEqual(row["title"], "Free & Great")
        self.assertEqual(row["old_price"], 24.0)
        self.assertEqual(row["url"], "https://store.steampowered.com/app/101/Some_Game/")
        self.assertEqual(row["discount_percent"], 100)
        self.assertEqual(row["image"], "https://shared.example/capsule.jpg")

    def test_steam_fetch_enriches_with_app_details(self) -> None:
        search_payload = {
            "success": 1,
            "total_count": 1,
            "results_html": _steam_row(
                "123", "The Great Game", "$15.00", "$0.00", "-100%"
            ),
        }
        details_payload = {
            "123": {
                "success": True,
                "data": {
                    "type": "dlc",
                    "name": "The Great Game",
                    "short_description": "A fun add-on.Only one.",
                    "developers": ["Dev One", "Dev Two"],
                    "header_image": "https://cdn.example/header.jpg",
                },
            }
        }

        def fake_get_json(url: str, timeout: float = 15, retries: int | None = None, **kwargs):
            if "appdetails" in url:
                return details_payload
            return search_payload

        with mock.patch.object(sources, "_get_json", side_effect=fake_get_json):
            result = sources.fetch_steam(
                now=datetime(2026, 12, 5, 12, tzinfo=timezone.utc), timeout=5
            )
        self.assertTrue(result["ok"])
        self.assertEqual(result["count"], 1)
        offer = result["offers"][0]
        self.assertEqual(offer["id"], "steam:123")
        self.assertEqual(offer["offer_type"], "dlc")
        self.assertEqual(offer["type_label"], "إضافة")
        self.assertEqual(offer["developer"], "Dev One, Dev Two")
        self.assertEqual(offer["description"], "A fun add-on. Only one.")
        self.assertEqual(offer["image"], "https://cdn.example/header.jpg")
        self.assertEqual(offer["old_price"], 15.0)

    def test_fetch_all_isolates_a_failed_store(self) -> None:
        now = datetime(2026, 12, 5, 12, tzinfo=timezone.utc)
        epic_ok = {
            "source": "epic",
            "ok": True,
            "error": None,
            "offers": [{"id": "epic:1"}],
            "upcoming": [{"id": "epic:up"}],
            "count": 1,
            "elapsed_ms": 20,
        }
        steam_fail = {
            "source": "steam",
            "ok": False,
            "error": "تعذر الاتصال بالمتجر",
            "offers": [],
            "upcoming": [],
            "count": 0,
            "elapsed_ms": 30,
        }
        with mock.patch.object(sources, "fetch_epic", return_value=epic_ok), mock.patch.object(
            sources, "fetch_steam", return_value=steam_fail
        ):
            result = sources.fetch_all(now=now)
        self.assertEqual([offer["id"] for offer in result["offers"]], ["epic:1"])
        self.assertEqual(result["sources"]["epic"]["ok"], True)
        self.assertEqual(result["sources"]["steam"]["ok"], False)
        self.assertEqual(result["sources"]["steam"]["error"], "تعذر الاتصال بالمتجر")
        self.assertEqual(len(result["upcoming"]), 1)


if __name__ == "__main__":
    unittest.main()
