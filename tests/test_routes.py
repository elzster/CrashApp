import unittest

from nycproject.app import app


class RouteSmokeTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_healthz(self):
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"status": "ok"})

    def test_favicon(self):
        response = self.client.get("/favicon.ico")
        self.assertEqual(response.status_code, 200)
        self.assertIn("image/svg+xml", response.content_type)

    def test_html_routes_load(self):
        routes = [
            "/",
            "/dash/",
            "/clusters/",
            "/boroughcomp/",
            "/sunburst/",
            "/top10/",
            "/heatmap/",
            "/contrib/",
            "/scope/",
            "/retrieval/",
            "/team/",
        ]

        for route in routes:
            with self.subTest(route=route):
                response = self.client.get(route)
                self.assertEqual(response.status_code, 200)
                body = response.get_data(as_text=True)
                self.assertIn("<!DOCTYPE html>", body)
                self.assertIn('id="main-content"', body)
                self.assertNotIn("<a class=\"nav-link\"", body)

    def test_legacy_testing_route_redirects(self):
        response = self.client.get("/testing/")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/dash/"))

    def test_json_routes_load(self):
        routes = [
            "/geojson/",
            "/map-crashes/?decimals=2",
            "/map-crashes/?decimals=2&month=2025-01",
            "/map-crashes/?decimals=2&borough=Brooklyn",
            "/heatmap-points/",
            "/heatmap-points/?scope=top10",
            "/heatmap-points/?scope=top10&month=2025-01&borough=Queens",
            "/heatmap-points/?scope=all&month=2025-01",
            "/top-roads-markers/",
            "/bounds/",
            "/datafile1/?limit=10",
            "/borough/?limit=10",
            "/borough/queens/?limit=10",
            "/borough/staten%20island/?limit=10",
            "/events/queens/",
            "/events/staten%20island/",
            "/summary/queens/",
            "/summary/statenisland/",
            "/topten/",
            "/factors/",
            "/totals_boroughs/",
        ]

        for route in routes:
            with self.subTest(route=route):
                response = self.client.get(route)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.content_type.startswith("application/json"))

    def test_pagination_and_borough_validation(self):
        page = self.client.get("/datafile1/?limit=5&offset=10").get_json()
        self.assertEqual(page["limit"], 5)
        self.assertEqual(page["offset"], 10)
        self.assertEqual(page["count"], 5)
        self.assertEqual(len(page["records"]), 5)
        self.assertGreater(page["total"], 80000)

        staten = self.client.get("/summary/staten%20island/").get_json()
        self.assertEqual(staten[0]["borough"], "Staten Island")
        self.assertGreater(staten[0]["borough_crashes"], 0)

        missing = self.client.get("/borough/atlantis/")
        self.assertEqual(missing.status_code, 404)

    def test_top_roads_markers_payload(self):
        markers = self.client.get("/top-roads-markers/").get_json()
        self.assertEqual(len(markers), 10)
        self.assertEqual(markers[0]["rank"], 1)
        self.assertIn("Belt Parkway", markers[0]["road"])


if __name__ == "__main__":
    unittest.main()
