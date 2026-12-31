import unittest
import json
from unittest.mock import Mock, patch
from datetime import datetime,timezone
import vehicle_feed as v

NOW=1798625000000
TOKEN="token-not-for-redistribution"
SESSION=Mock(spec=v.iam.Session, account=Mock(project="1"*32))
SESSION.current.return_value=TOKEN
CFG=v.settings("1"*32,"","fixture_CSP02Bridge01","fixture_CSP10Bridge01",SESSION,
               v07="fixture_CSP07Bridge01")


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

    def test_repair_ambient_and_selected_temperature_are_independent(self):
        props = dict(ambientValid=1, ambientTemp=22.5, ambientHumi=0, tempValid=1,
                     tempSource=1, deviceTemp=33, fanSpeed=12, remainingTasks=2)
        fields = self.read("V02", shadow("V02", props))[1]
        self.assertEqual(fields["环境温度 ℃"], 22.5)
        self.assertEqual(fields["环境湿度"], 0)
        self.assertNotIn("设备温度 ℃", fields)
        self.assertNotIn("风扇输出", fields)
        props.update(tempSource=0, deviceTemp=22.5)
        self.assertEqual(self.read("V02", shadow("V02", props))[1]["风扇输出"], 12)
        props.update(ambientValid=0, tempValid=0, deviceTemp=0, ambientTemp=0)
        fields = self.read("V02", shadow("V02", props))[1]
        self.assertFalse({"设备温度 ℃","环境温度 ℃","环境湿度","风扇输出"}.intersection(fields))
        self.assertEqual(fields["剩余任务"], 2)

    def test_repair_can_and_simulation_do_not_imply_measured_temperature(self):
        props = dict(canInitialized=1, canOnline=0, canRxCount=0, canTxCount=27,
                     canTempValid=0, canTemperature=0, simValid=0, simTemp=0, tempSource=1)
        fields = self.read("V02", shadow("V02", props))[1]
        self.assertEqual(fields["CAN 在线"], "否")
        self.assertEqual(fields["CAN 有效接收"], 0)
        self.assertEqual(fields["CAN 发送计数"], 27)
        self.assertFalse({"CAN 输入温度 ℃", "模拟输入温度 ℃"}.intersection(fields))
        props.update(canOnline=1, canRxCount=1, canTempValid=1, canTemperature=-2,
                     simValid=1, simTemp=34, deviceTemp=34, tempValid=1)
        fields = self.read("V02", shadow("V02", props))[1]
        self.assertEqual(fields["CAN 输入温度 ℃"], -2)
        self.assertEqual(fields["模拟输入温度 ℃"], 34)
        self.assertNotIn("设备温度 ℃", fields)

    def test_cockpit_has_its_own_expiry_and_cannot_replace_cleaning_data(self):
        from run import dashboard_state
        body = shadow("V10", dict(waterLevel=72, cleanliness=95.5, waterConsumed=1.2))
        cockpit = dict(service_id="SmartCockpit", reported=dict(
            event_time=datetime.fromtimestamp(NOW/1000-4, timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
            properties=dict(Temp="22.5", Humi="31.0", carSpd="0", Lumi="NaN",
                            btrNum=101, token=TOKEN, waterLevel=0)))
        body["shadow"].insert(0, cockpit)
        feed = v.Feed(Mock(return_value=(200, body)))

        def poll():
            with patch.object(v.tel, "now_ms", return_value=NOW), patch.object(feed.cancel, "wait", return_value=True):
                feed.poll("V10", CFG)

        def services(now):
            cars = dashboard_state(feed.snapshot(now))["cars"]
            return next(car["services"] for car in cars if car["id"] == "V10")

        poll()
        main, cabin = services(NOW)
        self.assertEqual(main["fields"], {"水位 %":72, "洁净度 %":95.5, "今日耗水 L":1.2})
        self.assertEqual(cabin["id"], "SmartCockpit")
        self.assertEqual(cabin["at"], NOW-4000)
        self.assertEqual(cabin["fields"], {"座舱温度 ℃":22.5, "座舱湿度 %":31, "车速 km/h":0})
        self.assertEqual(services(NOW+2001), [main])
        for stamp in ("invalid", datetime.fromtimestamp(NOW/1000-5, timezone.utc).strftime("%Y%m%dT%H%M%SZ")):
            cockpit["reported"]["event_time"] = stamp
            poll()
            self.assertEqual(services(NOW), [main])

    def test_motion_fields_reach_read_only_dashboard(self):
        from run import dashboard_state
        feed = v.Feed()
        for car, props in (("V07", dict(moving=1, emergency=0, pwmPct=40)),
                           ("V02", dict(moving=1, emergency=0, driveEnabled=1, leftPwm=-20, rightPwm=30))):
            at, fields = self.read(car, shadow(car, props))
            feed.rows[car] = at, fields, ""
        data = dashboard_state(feed.snapshot(NOW))
        self.assertTrue(data["readOnly"])
        self.assertNotIn("control", data)
        fields = {c["id"]: c["services"][0]["fields"] for c in data["cars"] if c["services"]}
        self.assertEqual(fields["V07"], {"运动标志":1, "急停标志":0, "驱动占空比 %":40})
        self.assertEqual(fields["V02"]["行驶授权状态"], 1)
        self.assertEqual(fields["V02"]["左轮PWM"], -20)

    def test_follow_speeds_up_only_selected_reader_until_expiry(self):
        for selected, elapsed, interval in (("V07", 1, 1), ("V02", 1, 3), ("V07", 4, 3)):
            waits = []
            def wait(seconds):
                waits.append(seconds)
                return feed.fetch.call_count == 2
            feed = v.Feed(Mock(return_value=(200, shadow("V07", dict(moving=1)))))
            with patch.object(v.time, "monotonic", return_value=10) as clock, \
                    patch.object(v.tel, "now_ms", return_value=NOW), patch.object(feed.cancel, "wait", wait):
                feed.follow(selected)
                clock.return_value += elapsed
                feed.poll("V07", CFG)
            self.assertEqual(sum(waits[:-1]), interval)

    def test_patrol_idle_and_expiry(self):
        from run import dashboard_state
        body = shadow("V07", dict(patrolState="IDLE", controlMode="MANUAL", moving=0,
                                  emergency=0, spot="", windSpeed="", windSource="", pwmPct=0))
        fetch = Mock(return_value=(200, body))
        feed = v.Feed(fetch)
        with patch.object(v.tel, "now_ms", return_value=NOW), patch.object(feed.cancel, "wait", return_value=True):
            feed.poll("V07", CFG)
        fetch.assert_called_once_with(v.HOST, CFG[0], CFG[2]["V07"], "", TOKEN)
        def patrol(now):
            car, = [c for c in dashboard_state(feed.snapshot(now))["cars"] if c["id"] == "V07"]
            return car
        self.assertEqual(patrol(NOW)["status"], "fresh")
        service, = patrol(NOW)["services"]
        self.assertEqual(service["id"], "PatrolVehicle")
        self.assertEqual(service["fields"], {"巡检状态":"空闲", "控制模式":"手动", "运动标志":0,
                                             "急停标志":0, "驱动占空比 %":0})
        self.assertEqual(patrol(NOW+6001)["status"], "stale")
        self.assertEqual(patrol(NOW+6001)["services"][0]["fields"], {})

    def test_expired_shadow_connection_diagnosis(self):
        from run import dashboard_state
        car = "V07"
        fetch = Mock(return_value=(200, shadow(car, dict(patrolState="IDLE"))))
        expired = NOW + v.TTL + 1
        for status in ("ONLINE", "OFFLINE", None):
            with self.subTest(status=status):
                lookup = Mock(return_value=status, side_effect=TimeoutError if status is None else None)
                feed = v.Feed(fetch, lookup)
                with patch.object(v.tel, "now_ms", return_value=expired), patch.object(feed.cancel, "wait", return_value=True):
                    feed.poll(car, CFG)
                lookup.assert_called_once_with(v.HOST, CFG[0], CFG[2][car], "", TOKEN)
                rows = dashboard_state(feed.snapshot(expired))["cars"]
                row = next(r for r in rows if r["id"] == car)
                self.assertEqual(row.get("deviceStatus"), status)
                self.assertEqual(row["status"], "stale")
                self.assertEqual(row["services"][0]["fields"], {})

    def test_fresh_report_clears_cached_offline_status(self):
        car = "V10"
        feed = v.Feed(Mock(return_value=(200, shadow(car, dict(waterLevel=78)))), Mock())
        feed.connections[car] = "OFFLINE"
        with patch.object(v.tel, "now_ms", return_value=NOW), patch.object(feed.cancel, "wait", return_value=True):
            feed.poll(car, CFG)
        feed.lookup.assert_not_called()
        self.assertNotIn(car, feed.connections)
        self.assertTrue(next(r for r in feed.snapshot(NOW)["rows"] if r["id"] == car)["fresh"])

    @patch("telemetry.fetch")
    def test_device_status_checks_identity_and_status(self, fetch):
        device = CFG[2]["V07"]
        for identity, state, expected in ((device, "OFFLINE", "OFFLINE"), (device, "UNKNOWN", None),
                                          (CFG[2]["V10"], "ONLINE", None)):
            fetch.return_value = (200, dict(device_id=identity, status=state))
            self.assertEqual(v.tel.device_status(v.HOST, CFG[0], device, "", TOKEN), expected)

    def test_patrol_spot_and_wind_source(self):
        props = dict(spot="H00001", checkedSpot="H00002", windSpeed="4.2", windSource="real", pwmPct=101)
        self.assertEqual(self.read("V07", shadow("V07", props))[1], {"巡检镜位":"H00001", "风速 m/s":4.2})
        props.update(spot="", windSource="sim")
        self.assertEqual(self.read("V07", shadow("V07", props))[1], {"模拟风速 m/s":4.2})
        with self.assertRaises(ValueError):
            v.settings(CFG[0], "", CFG[2]["V02"], CFG[2]["V10"], SESSION, v07=CFG[2]["V10"])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            v.settings("1"*32,"",CFG[2]["V10"],CFG[2]["V02"],SESSION)
        for props in ({"pumpSt":"script"},{"windSpeed":5},{"waterLevel":101}):
            with self.assertRaises(ValueError):
                self.read("V10",shadow("V10",props))

    @patch.dict("os.environ", {}, clear=True)
    @patch("iam.CONFIG")
    @patch("vehicle_feed.threading.Thread")
    def test_start_uses_one_config_and_shared_session(self, thread, config):
        config.read_text.return_value = json.dumps(dict(
            host=v.HOST, PROJECT=CFG[0], INSTANCE="", **CFG[2],
            iam=dict(region="cn-north-4", domain="example", user="reader", password="fixture")))
        feed = v.Feed()
        feed.start()
        config.read_text.assert_called_once()
        readers = [call.kwargs["args"] for call in thread.call_args_list]
        self.assertEqual([car for car, _ in readers], ["V02", "V10", "V07"])
        self.assertEqual(thread.return_value.start.call_count, 3)
        session = readers[0][1][-1]
        self.assertIsInstance(session, v.iam.Session)
        self.assertTrue(all(cfg[-1] is session for _, cfg in readers))
        self.assertEqual(session.account.password, "fixture")

    @patch("vehicle_feed.threading.Thread")
    def test_legacy_config_keeps_existing_readers(self, thread):
        from run import dashboard_state
        legacy = v.settings(CFG[0], "", CFG[2]["V02"], CFG[2]["V10"], SESSION)
        feed = v.Feed()
        with patch.object(v, "load_settings", return_value=legacy):
            feed.start()
        self.assertEqual(thread.return_value.start.call_count, 2)
        cars = dashboard_state(feed.snapshot())["cars"]
        self.assertEqual({c["id"]: c["status"] for c in cars},
                         {"V02":"waiting", "V10":"waiting", "V07":"unconfigured"})

    @patch("iam.CONFIG")
    def test_invalid_config_visible_on_dashboard(self, config):
        from run import dashboard_state
        config.read_text.return_value = '{"iam": "private-value"'
        feed = v.Feed(Mock())
        feed.start()
        for car in dashboard_state(feed.snapshot())["cars"][:2]:
            self.assertEqual(car["status"], "error")
            self.assertIn("vehicle-ids.json", car["message"])
            self.assertNotIn("private-value", car["message"])
        feed.fetch.assert_not_called()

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
        feed.poll("V10",CFG)
        self.assertEqual(fetch.call_count, 2)
        fetch.assert_called_with(v.HOST,CFG[0],CFG[2]["V10"],"",TOKEN)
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
            feed.poll("V02", CFG)
            self.assertEqual(client.return_value.request.call_count, 2)
            self.assertEqual(client.return_value.close.call_count, 2)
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
        feed.poll("V02", CFG)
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
