from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import time
import unittest
from unittest.mock import Mock, patch

import iam
import vehicle_feed as vehicles


class IAMTests(unittest.TestCase):
    def setUp(self):
        self.account = iam.Account("example", "reader", "1"*32, 300, "example-password")
        self.session = iam.Session(self.account)
        self.expiry = time.time() + 3600
        self.config = vehicles.settings(self.account.project, "", "a_CSP02Bridge01",
                                        "a_CSP10Bridge01", self.session)

    @patch("iam.HTTPSConnection")
    def test_request_and_response(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 201
        response.getheader.side_effect = {"X-Subject-Token":"correct", "X-IAM-Trace-Id":"wrong"}.get
        data = {"project":{"id":self.account.project},
                "expires_at":datetime.fromtimestamp(self.expiry,timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
        response.read.return_value = json.dumps({"token":data}).encode()
        self.assertEqual(self.session.current(), "correct")
        args = connection.return_value.request.call_args.args
        self.assertEqual(args[:2], ("POST", "/v3/auth/tokens"))
        auth = json.loads(args[2])["auth"]
        self.assertEqual(auth["scope"], {"project":{"id":self.account.project}})
        self.assertEqual(auth["identity"], {"methods":["password"], "password":{"user":{
            "domain":{"name":"example"}, "name":"reader", "password":self.account.password}}})
        self.assertNotIn(self.account.password, repr(self.account))
        data["project"]["id"] = "2"*32
        response.read.return_value = json.dumps({"token":data}).encode()
        with self.assertRaises(iam.AuthError):
            self.account.issue()

    @patch.object(iam.Account, "issue")
    def test_shared_refresh(self, issue):
        issue.side_effect = [("first",self.expiry), ("next",self.expiry+3600)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(self.session.current,[None,None])), ["first","first"])
        self.assertEqual(issue.call_count, 1)
        with patch("iam.time.time", return_value=self.expiry-299):
            self.assertEqual(self.session.current(), "next")
            self.assertEqual(self.session.current(rejected="first"), "next")
        self.assertEqual(issue.call_count, 2)

    @patch.object(iam.Account, "issue")
    def test_refresh_on_invalid_token_only(self, issue):
        issue.side_effect = [("first",self.expiry), ("next",self.expiry)]
        fetch = Mock(side_effect=[(403, {"body":{"error_code":"IOTDA.000004"}}),
                                  (403, {"body":{"error_code":"Forbidden"}}),
                                  (403, {"body":{"error_code":"Forbidden"}})])
        feed = vehicles.Feed(fetch)
        for car in ("V02","V10"):
            feed.poll(feed.cancel, car, self.config)
        self.assertEqual([call.args[-1] for call in fetch.call_args_list], ["first","next","next"])
        self.assertEqual(issue.call_count, 2)

    @patch("iam.HTTPSConnection")
    def test_login_failure_stops_both_readers(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 401
        fetch = Mock()
        feed = vehicles.Feed(fetch)
        for car in ("V02","V10"):
            feed.poll(feed.cancel,car,self.config)
        self.assertEqual(connection.call_count, 1)
        fetch.assert_not_called()
        state = json.dumps(feed.snapshot(), ensure_ascii=False)
        self.assertIn("IAM 拒绝登录", state)
        self.assertNotIn(self.account.password, state)

    @patch("iam.HTTPSConnection")
    def test_empty_password_never_sent(self, connection):
        for value in ("", "******"):
            with self.assertRaises(iam.AuthError):
                iam.Account("example","reader","1"*32,300,value).issue()
        connection.assert_not_called()
