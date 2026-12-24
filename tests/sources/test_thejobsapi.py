import json
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from cairn import sources
from cairn.core import net, secrets


def reply(jobs, cursor=None):
    body = json.dumps({"jobs": jobs, "next_cursor": cursor}).encode()
    return net.Response(body, "application/json", "", 200)


JOB = {"id": 42, "title": "Software Engineer", "organization": "Example",
       "url": "https://example.com/jobs/42", "remote": True,
       "locations": [{"label": "Austin, TX"}], "posted_at": "2026-11-07T09:12:00Z"}


class JobsAPI(unittest.TestCase):
    def test_sample_does_not_read_the_key(self):
        with mock.patch.object(secrets, "get_key") as key, mock.patch.object(
                net, "get", return_value=reply([JOB])) as get:
            row, = sources.fetch(sources.Source("thejobsapi_sample", "engineer"))
        key.assert_not_called()
        self.assertEqual(urlsplit(get.call_args.args[0]).path, "/v1/demo/jobs")
        self.assertEqual(get.call_args.kwargs["headers"], {})
        self.assertEqual(row["id"], "thejobsapi:42")
        self.assertEqual(row["company_name"], "Example")
        self.assertEqual(row["locations"], ["Austin, TX", "Remote"])
        self.assertEqual(row["date_updated"], row["date_posted"])

    def test_account_follows_an_empty_page_without_forwarding_credentials(self):
        with mock.patch.object(secrets, "get_key", return_value="test"), mock.patch.object(
                net, "get", side_effect=[reply([], "page2"), reply([JOB])]) as get:
            rows = sources.fetch(sources.Source("thejobsapi", "software engineer"))
        self.assertEqual(len(rows), 1)
        first, second = get.call_args_list
        self.assertFalse(first.kwargs["allow_redirects"])
        self.assertEqual(first.kwargs["headers"], {"Authorization": "Bearer test"})
        url = urlsplit(second.args[0])
        self.assertEqual(url.path, "/v1/jobs")
        self.assertEqual(parse_qs(url.query), {"country": ["US"], "title": ["software engineer"],
                                               "limit": ["50"], "cursor": ["page2"]})

    def test_missing_key_or_incomplete_fetch_does_not_delist_old_jobs(self):
        spec = sources.Source("thejobsapi", "engineer")
        with mock.patch.object(net, "get", return_value=reply([], "again")) as get:
            with mock.patch.object(secrets, "get_key", return_value=None):
                self.assertEqual(sources.fetch_all([spec]), [])
            get.assert_not_called()
            with mock.patch.object(secrets, "get_key", return_value="test"):
                self.assertEqual(sources.fetch_all([spec]), [])
