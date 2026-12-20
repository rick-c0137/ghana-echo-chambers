import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import twitterapi_topup_2024 as topup


def page(ids, cursor=""):
    r = Mock(status_code=200)
    r.json.return_value = {"tweets": [{"id": i} for i in ids], "next_cursor": cursor}
    return r


@patch.dict(os.environ, {"BLIPBIRD_API_KEY": "new", "TWITTERAPI_IO_KEY": "old"}, clear=True)
@patch.object(topup, "HASHTAGS", ["#example"])
class TopUpTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        base = patch.object(topup, "BASE_DIR", folder.name)
        base.start()
        self.addCleanup(base.stop)
        self.log = io.StringIO()

    def run_collector(self, *pages):
        with patch.object(topup.requests, "get", side_effect=pages) as get, redirect_stdout(self.log), \
                patch("sys.argv", ["topup", "--sleep", "0", "--max-new", "2"]):
            topup.main()
        return get

    def test_cost_includes_existing_ids_and_the_entire_final_page(self):
        (self.folder / "ghana_2024_tweets_1.json").write_text('[{"id":"1"}]')
        get = self.run_collector(page(["1", "2"], "next"), page(["2", "3", "4"]))
        self.assertIn("$0.0015", self.log.getvalue())
        self.assertEqual(get.call_args.kwargs["params"]["cursor"], "next")
        for call in get.call_args_list:
            self.assertEqual(call.args[0], "https://api.blipbird.com/twitter/tweet/advanced_search")
            self.assertEqual(call.kwargs["headers"]["X-API-Key"], "new")
            self.assertFalse(call.kwargs["allow_redirects"])
        merged = next(self.folder.glob("*merged.json"))
        self.assertEqual([t["id"] for t in json.loads(merged.read_text())], ["1", "2", "3"])

    def test_empty_last_page_has_a_minimum_but_no_extra_post(self):
        self.run_collector(page(["1"], "next"), page([]))
        self.assertIn("Returned     : 1 before deduplication", self.log.getvalue())
        self.assertIn("Est. cost    : $0.0006", self.log.getvalue())

    def test_repeated_cursor_stops_at_two_pages(self):
        get = self.run_collector(page(["1"], "same"), page(["1"], "same"))
        self.assertEqual(get.call_count, 2)
        self.assertIn("TOP-UP PARTIAL", self.log.getvalue())

    def test_invalid_response_saves_only_previously_collected_posts(self):
        bad = Mock(status_code=200)
        bad.json.return_value = {"tweets": {"error": "bad page"}}
        self.run_collector(page(["1"], "next"), bad)
        self.assertIn("TOP-UP PARTIAL", self.log.getvalue())
        merged = next(self.folder.glob("*merged.json"))
        self.assertEqual(json.loads(merged.read_text()), [{"id": "1"}])

    def test_legacy_failure_leaves_no_spurious_corpus(self):
        del os.environ["BLIPBIRD_API_KEY"]
        url, key, _ = topup.reader()
        self.assertEqual((url, key), ("https://api.twitterapi.io/twitter/tweet/advanced_search", "old"))
        with self.assertRaisesRegex(SystemExit, "410"):
            self.run_collector(Mock(status_code=410, text="service_discontinued"))
        self.assertEqual(list(self.folder.iterdir()), [])
