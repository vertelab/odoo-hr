# -*- coding: utf-8 -*-
# Copyright (C) 2026 Vertel Sverige AB <info@vertel.se>
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

"""Discovery when Overpass does not answer.

Two rules are tested here:

- When no mirror answers, the error message carries the last error (HTTP 502,
  timeout, bad JSON) — "not answering" alone cannot tell "try again" from
  "this will never work" — and the catalogue is unchanged.
- When Overpass is down, a restaurant can still be added by hand: name +
  address, geocoded through Nominatim. A failed geocode creates the restaurant
  without a position and says so.
"""

import io
import json
import urllib.error
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


class _Response(io.BytesIO):
    """Minimal urlopen response: a context manager over bytes."""

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


@tagged("post_install", "-at_install")
class TestDiscoveryResilience(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Wizard = cls.env["lunch.discovery.wizard"]
        cls.Choice = cls.env["lunch.choice"]
        cls.param = cls.env["ir.config_parameter"].sudo()

    def setUp(self):
        super().setUp()
        self._set("hr_lunch.company_lat", "58.4109")
        self._set("hr_lunch.company_lon", "15.6216")

    def _set(self, key, value):
        if hasattr(self.param, "set_str"):
            self.param.set_str(key, value)
        else:
            self.param.set_param(key, value)

    def _wizard(self):
        return self.Wizard.create({"radius_m": 2000, "max_results": 50})

    def test_last_error_is_carried_into_the_message(self):
        """All mirrors 502 -> the message names the 502, not just "not answering"."""
        error = urllib.error.HTTPError(
            "https://overpass-api.de/api/interpreter", 502, "Bad Gateway", {}, None
        )
        with patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaises(UserError) as caught:
                self._wizard().fetch_suggestions()
        self.assertIn("502", str(caught.exception))

    def test_timeout_is_reported_as_timeout(self):
        """A TimeoutError is distinguishable from an HTTP error."""
        with patch("urllib.request.urlopen", side_effect=TimeoutError("timed out")):
            with self.assertRaises(UserError) as caught:
                self._wizard().fetch_suggestions()
        self.assertIn("timed out", str(caught.exception))

    def test_html_error_page_is_reported(self):
        """HTTP 200 with an HTML error page is not an answer — the JSON error is."""
        html = b"<html><body>runtime error</body></html>"
        with patch("urllib.request.urlopen", return_value=_Response(html)):
            with self.assertRaises(UserError) as caught:
                self._wizard().fetch_suggestions()
        self.assertIn("Expecting value", str(caught.exception))

    def test_catalogue_is_unchanged_when_no_mirror_answers(self):
        before = self.Choice.search_count([])
        error = urllib.error.HTTPError(
            "https://overpass-api.de/api/interpreter", 502, "Bad Gateway", {}, None
        )
        with patch("urllib.request.urlopen", side_effect=error):
            with self.assertRaises(UserError):
                self._wizard().fetch_suggestions()
        self.assertEqual(self.Choice.search_count([]), before)

    def test_first_mirror_wins_and_the_rest_are_not_called(self):
        """A 200 from the first mirror is used; the others are not called."""
        payload = json.dumps({"elements": []}).encode("utf-8")
        calls = []

        def urlopen(request, timeout=None):
            calls.append(request.full_url)
            return _Response(payload)

        with patch("urllib.request.urlopen", side_effect=urlopen):
            self._wizard().fetch_suggestions()
        self.assertEqual(len(calls), 1)
        self.assertIn("overpass-api.de", calls[0])

    def test_manual_row_creates_restaurant_with_geocoded_position(self):
        """Name + address -> a restaurant at the Nominatim position."""
        wizard = self._wizard()
        wizard.manual_name = "Manual Kebab"
        wizard.manual_address = "Storgatan 5, Linköping"
        nominatim = json.dumps([{"lat": "58.4109", "lon": "15.6216"}]).encode("utf-8")
        with patch("urllib.request.urlopen", return_value=_Response(nominatim)):
            wizard.action_add_manual()
        restaurant = self.Choice.search([("rest_name", "=", "Manual Kebab")])
        self.assertEqual(len(restaurant), 1)
        self.assertAlmostEqual(restaurant.geo_lat, 58.4109, places=4)
        self.assertAlmostEqual(restaurant.geo_lon, 15.6216, places=4)

    def test_manual_row_without_geocode_creates_restaurant_without_position(self):
        """A failed geocode still creates the restaurant, and says so."""
        wizard = self._wizard()
        wizard.manual_name = "No Position Cafe"
        wizard.manual_address = "Okänd adress 1"
        with patch("urllib.request.urlopen", side_effect=TimeoutError("timed out")):
            result = wizard.action_add_manual()
        restaurant = self.Choice.search([("rest_name", "=", "No Position Cafe")])
        self.assertEqual(len(restaurant), 1)
        self.assertFalse(restaurant.geo_lat)
        self.assertFalse(restaurant.geo_lon)
        self.assertEqual(result["params"]["type"], "warning")

    def test_manual_row_without_name_creates_nothing(self):
        wizard = self._wizard()
        wizard.manual_name = ""
        wizard.manual_address = "Storgatan 5"
        before = self.Choice.search_count([])
        result = wizard.action_add_manual()
        self.assertEqual(self.Choice.search_count([]), before)
        self.assertEqual(result["params"]["type"], "warning")
