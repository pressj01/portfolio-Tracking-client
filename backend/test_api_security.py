import os
import stat
import tempfile
import unittest
from unittest.mock import patch

import api_security
import app as app_module

TOKEN = "test-token-123"
FLASK_APP = app_module.app


class ApiTokenGuardTest(unittest.TestCase):
    def setUp(self):
        self.client = FLASK_APP.test_client()
        api_security.enable(FLASK_APP, TOKEN)

    def tearDown(self):
        FLASK_APP.config.pop("API_TOKEN", None)

    def get(self, path, **headers):
        return self.client.get(path, headers=headers)

    def test_a_request_without_the_token_is_refused(self):
        self.assertEqual(self.get("/api/license/status").status_code, 401)

    def test_a_wrong_token_is_refused(self):
        response = self.get("/api/license/status", **{"X-Portfolio-Token": "nope"})
        self.assertEqual(response.status_code, 401)

    def test_the_right_token_is_accepted(self):
        response = self.get("/api/license/status", **{"X-Portfolio-Token": TOKEN})
        self.assertEqual(response.status_code, 200)

    def test_another_site_is_refused_even_with_the_token(self):
        response = self.get(
            "/api/license/status",
            **{"X-Portfolio-Token": TOKEN, "Origin": "https://evil.example"},
        )
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("Access-Control-Allow-Origin", response.headers)

    def test_the_packaged_app_origin_is_accepted_and_may_read(self):
        response = self.get(
            "/api/license/status", **{"X-Portfolio-Token": TOKEN, "Origin": "null"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("Access-Control-Allow-Origin"), "null")

    def test_health_stays_open_and_hides_the_token(self):
        with patch.dict(os.environ, {api_security.TOKEN_ENV: TOKEN}):
            response = self.get("/api/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json()["instance_token_sha256"], api_security.token_fingerprint(TOKEN)
        )
        self.assertNotIn(TOKEN, response.get_data(as_text=True))

    def test_preflight_from_another_site_gets_no_cors_grant(self):
        response = self.client.options(
            "/api/settings",
            headers={
                "Origin": "https://evil.example",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        self.assertNotIn("Access-Control-Allow-Origin", response.headers)

    def test_a_cross_site_upload_is_refused_before_it_is_saved(self):
        response = self.client.post(
            "/api/import/excel",
            headers={"Origin": "https://evil.example"},
            data={"file": (tempfile.SpooledTemporaryFile(), "../../x.csv")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 403)

    def test_the_guard_is_off_until_enabled(self):
        FLASK_APP.config.pop("API_TOKEN", None)
        self.assertEqual(self.get("/api/license/status").status_code, 200)


class ResolveTokenTest(unittest.TestCase):
    def test_a_launcher_token_is_used_and_nothing_is_written(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(
            os.environ, {api_security.TOKEN_ENV: "from-launcher"}
        ):
            self.assertEqual(api_security.resolve_token(folder), "from-launcher")
            self.assertFalse(os.path.exists(os.path.join(folder, api_security.TOKEN_FILE_NAME)))

    def test_a_source_run_makes_a_token_and_saves_it_privately(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {}, clear=False):
            os.environ.pop(api_security.TOKEN_ENV, None)
            token = api_security.resolve_token(folder)
            path = os.path.join(folder, api_security.TOKEN_FILE_NAME)
            with open(path, encoding="utf-8") as handle:
                self.assertEqual(handle.read(), token)
            self.assertGreaterEqual(len(token), 32)
            if os.name == "posix":
                # Windows has no owner-only mode bits (os.stat reports 0o666);
                # there the file takes its folder's permissions.
                self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
            self.assertEqual(os.environ[api_security.TOKEN_ENV], token)


class UploadPathTest(unittest.TestCase):
    def assert_inside_uploads(self, path):
        folder = os.path.realpath(app_module.UPLOAD_FOLDER)
        self.assertEqual(os.path.dirname(os.path.realpath(path)), folder)

    def test_traversal_names_stay_in_the_upload_folder(self):
        for name in (
            "../../../.zshrc",
            "/etc/passwd",
            "..\\..\\Windows\\win.ini",
            "C:\\Users\\me\\portfolio.xlsx",
            "",
            None,
            "..",
        ):
            with self.subTest(name=name):
                self.assert_inside_uploads(app_module._upload_path("", name))

    def test_the_extension_the_parsers_read_is_kept(self):
        self.assertTrue(app_module._upload_path("txn_", "Positions.CSV").endswith("_Positions.csv"))
        self.assertTrue(app_module._upload_path("", "../x.xlsx").endswith("_x.xlsx"))
        # A stem secure_filename empties still keeps its extension.
        self.assertTrue(app_module._upload_path("", "持仓.xlsx").endswith("_upload.xlsx"))

    def test_two_uploads_of_one_name_do_not_collide(self):
        self.assertNotEqual(
            app_module._upload_path("", "a.csv"), app_module._upload_path("", "a.csv")
        )

    def test_prefix_is_kept(self):
        name = os.path.basename(app_module._upload_path("weekly_", "w.xlsx"))
        self.assertTrue(name.startswith("weekly_"))


if __name__ == "__main__":
    unittest.main()
