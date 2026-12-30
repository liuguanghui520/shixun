import unittest
import json
from unittest.mock import Mock, patch
from datetime import datetime,timezone
import vehicle_feed as v

NOW=1798625000000
TOKEN="token-not-for-redistribution"
CFG=v.settings("1"*32,"","fixture_CSP02Bridge01","fixture_CSP10Bridge01",TOKEN)


def shadow(car,props):
    return dict(device_id=CFG[2][car],shadow=[dict(service_id=v.SERVICES[car],reported=dict(
        event_time=datetime.fromtimestamp(NOW/1000,timezone.utc).strftime("%Y%m%dT%H%M%SZ"),properties=props))])


class FeedTests(unittest.TestCase):
    def read(self,car,body):
        return v.project_fields(car,CFG[2][car],body,NOW)

    def test_repair(self):
        body=shadow("V02",dict(enabled=0,emergency=0,moving=0,hasTask=0,taskId=0,canOnline=1,tempSource=1,tempValid=1,ambientValid=1,deviceTemp=36))
        ts,fields=self.read("V02",body)
        self.assertEqual(ts,NOW)
        self.assertEqual(fields["CAN 在线"],"是")
        self.assertEqual(fields["车辆已启用"],"否")
        self.assertNotIn("设备温度 ℃",fields)
        body["shadow"][0]["reported"]["properties"]["tempSource"]=0
        self.assertEqual(self.read("V02",body)[1]["设备温度 ℃"],36)

    def test_clean(self):
        ts,fields=self.read("V10",shadow("V10",dict(pumpSt="OFF",brushSt="OFF",workMode="IDLE",
            armState="STOWED",windSpeed=4.2,waterLevel="78",token=TOKEN,brushRpm=0)))
        self.assertEqual(fields,{"水泵":"关","滚刷":"关","作业模式":"空闲","臂态":"收拢","水位 %":78,"滚刷 rpm":0})
        with self.assertRaises(ValueError):
            self.read("V02",shadow("V10",dict(pumpSt="ON")))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            v.settings("1"*32,"",CFG[2]["V10"],CFG[2]["V02"],TOKEN)
        for props in ({"pumpSt":"script"},{"windSpeed":5},{"waterLevel":101}):
            with self.assertRaises(ValueError):
                self.read("V10",shadow("V10",props))

    def test_subject_token(self):
        trace = "token_cn-north-4_null_" + "0"*32
        headers = {"X-IAM-Trace-Id": trace, "X-Subject-Token": TOKEN, "Set-Cookie":"unused"}
        self.assertEqual(v.subject_token(json.dumps(headers)), TOKEN)
        self.assertEqual(v.subject_token("  " + TOKEN + "  "), TOKEN)
        for value in (trace, "X-IAM-Trace-Id: " + trace, "{}", '{"X-Subject-Token":null}', "{"):
            with self.assertRaises(ValueError):
                v.subject_token(value)

    def test_status(self):
        feed=v.Feed()
        feed.rows["V02"]=(NOW,{"工单号":32},"")
        self.assertTrue(feed.snapshot(NOW)["rows"][0]["fresh"])
        self.assertFalse(feed.snapshot(NOW)["rows"][1]["fresh"])
        for t in (NOW-1,NOW+6001):
            self.assertEqual(feed.snapshot(t)["rows"][0]["fields"],{})
        feed.stop()
        self.assertEqual(feed.snapshot(NOW)["rows"][0]["fields"],{})

    def test_unauthorized(self):
        fetch=Mock(return_value=(401,None))
        feed=v.Feed(fetch)
        feed.poll(feed.cancel,"V10",CFG)
        fetch.assert_called_once_with(v.HOST,CFG[0],CFG[2]["V10"],"",TOKEN)
        result=feed.snapshot()
        self.assertEqual(result["rows"][1]["message"],"令牌失效")
        self.assertNotIn(TOKEN,json.dumps(result))

    def test_iotda_invalid_token(self):
        from run import dashboard_state
        payload = {"error_code": "IOTDA.000004", "error_msg": "Invalid access token."}
        response = Mock(status=403)
        response.read.return_value = json.dumps(payload).encode()
        response.getheader.side_effect = {"X-Request-Id": "example-id"}.get
        with patch.object(v.tel, "HTTPSConnection") as client:
            client.return_value.getresponse.return_value = response
            feed = v.Feed()
            feed.poll(feed.cancel, "V02", CFG)
            client.return_value.request.assert_called_once()
            client.return_value.close.assert_called_once()
        state = dashboard_state(feed.snapshot())
        car = state["cars"][0]
        self.assertEqual(car["message"], "访问令牌无效")
        self.assertEqual(car["cloudError"]["httpStatus"], 403)
        self.assertEqual(car["cloudError"]["body"], payload)
        self.assertEqual(car["cloudError"]["requestId"], "example-id")
        self.assertNotIn(TOKEN, json.dumps(state))
        feed.stop()
        self.assertNotIn("cloudError", feed.snapshot()["rows"][0])

    def test_other_forbidden_and_redaction(self):
        payload = {"error": {"code": "Forbidden", "message": "Denied " + TOKEN,
                             "details": [{"password":"dummy-password", "device":CFG[2]["V02"]}]}}
        response = Mock(status=403)
        response.read.return_value = json.dumps(payload).encode()
        response.getheader.return_value = None
        detail = v.tel.error_detail(response, CFG[0], CFG[2]["V02"], "", TOKEN)
        feed = v.Feed(Mock(return_value=(403, detail)))
        feed.poll(feed.cancel, "V02", CFG)
        row = feed.snapshot()["rows"][0]
        self.assertEqual(row["message"], "云端拒绝访问 (403)")
        self.assertEqual(row["cloudError"]["body"]["error"]["code"], "Forbidden")
        for value in (TOKEN, "dummy-password", CFG[2]["V02"]):
            self.assertNotIn(value, json.dumps(row))

    def test_non_json_error(self):
        response = Mock(status=503)
        response.read.return_value = b"Unavailable"
        response.getheader.return_value = None
        detail = v.tel.error_detail(response, CFG[0], CFG[2]["V02"], "", TOKEN)
        self.assertEqual(detail["body"], "Unavailable")
        self.assertFalse(detail["truncated"])

if __name__=="__main__":
    unittest.main()
