"""Project-scoped Huawei IAM tokens for the two local IoTDA readers."""
from dataclasses import dataclass, field
from datetime import datetime
from http.client import HTTPSConnection, HTTPException
import json
from pathlib import Path
import re
import threading
import time

CONFIG = Path(__file__).with_name("vehicle-ids.json")
IAM_HOST = "iam.cn-north-4.myhuaweicloud.com"


class AuthError(Exception):
    """Safe to display. Never include an IAM response body or password."""


@dataclass(frozen=True)
class Account:
    domain: str
    user: str
    project: str
    margin: int
    password: str = field(repr=False)

    @classmethod
    def load(cls):
        try:
            data = json.loads(CONFIG.read_text("utf-8-sig"))
            cfg = data["iam"]
            account = cls(cfg["domain"], cfg["user"], data["PROJECT"],
                          cfg.get("refresh_before_seconds", 300), cfg.get("password", ""))
            if (cfg["region"] != "cn-north-4"
                    or not re.fullmatch("[0-9a-fA-F]{32}", account.project)
                    or not all(re.fullmatch(r"[^/\s]{1,128}", v) for v in (account.domain, account.user))
                    or not isinstance(account.password, str)
                    or type(account.margin) is not int or not 30 <= account.margin <= 3600):
                raise ValueError
            return account
        except (OSError, KeyError, TypeError, ValueError):
            raise AuthError("请核对 vehicle-ids.json 的项目与 IAM 配置") from None

    def issue(self):
        password = self.password
        if not password or password == "******":
            raise AuthError("请填写 vehicle-ids.json 中的 iam.password")
        user = dict(domain={"name": self.domain}, name=self.user, password=password)
        auth = dict(identity=dict(methods=["password"], password={"user": user}),
                    scope={"project": {"id": self.project}})
        conn = HTTPSConnection(IAM_HOST, timeout=10)
        try:
            conn.request("POST", "/v3/auth/tokens", json.dumps({"auth": auth}).encode(),
                         {"Content-Type": "application/json", "Accept": "application/json"})
            response = conn.getresponse()
            if response.status != 201:
                if response.status == 429 or response.status >= 500:
                    raise OSError("IAM 暂不可用")
                raise AuthError(f"IAM 拒绝登录 (HTTP {response.status})，请核对账号、密码和项目")
            token = response.getheader("X-Subject-Token") or ""
            info = json.loads(response.read(2 * 1024 * 1024))["token"]
            expires = datetime.fromisoformat(info["expires_at"].replace("Z", "+00:00"))
            if (not re.fullmatch(r"[!-~]{1,32768}", token)
                    or info["project"]["id"] != self.project or expires.tzinfo is None
                    or expires.timestamp() <= time.time() + 10):
                raise ValueError
            return token, expires.timestamp()
        except (ValueError, TypeError, KeyError, AttributeError):
            raise AuthError("IAM 未返回有效的项目令牌或过期时间") from None
        finally:
            conn.close()


class Session:
    """One refresh in flight across both vehicles. Stop on invalid credentials."""
    def __init__(self, account):
        self.account = account
        self.lock = threading.Lock()
        self.token = None
        self.refresh_at = 0
        self.failure = None
        self.retry_at = 0

    def _install(self, token, expiry):
        self.token = token
        self.refresh_at = expiry - min(self.account.margin, (expiry - time.time()) / 2)

    def current(self, rejected=None):
        with self.lock:
            if self.failure:
                raise AuthError(self.failure)
            now = time.time()
            if self.token and self.token != rejected and now < self.refresh_at:
                return self.token
            if now < self.retry_at:
                raise OSError("IAM 暂不可用")
            try:
                self._install(*self.account.issue())
            except AuthError as exc:
                self.failure = str(exc)
                raise
            except (OSError, HTTPException):
                self.retry_at = time.time() + 60
                raise OSError("IAM 暂不可用") from None
            return self.token
