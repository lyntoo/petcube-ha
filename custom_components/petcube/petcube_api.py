import json
import logging
import urllib.request
import urllib.error

BASE_URL = "https://api.petcube.com"
# The login only returns the access_token (JWT) the API now requires when the app version is sent.
APP_HEADERS = {
    "Accept": "application/json",
    "User-Agent": "Petcube/8.10.0 Android",
    "X-App-Platform": "android",
    "X-App-AVer": "8.10.0",
}

_LOGGER = logging.getLogger(__name__)


class PetcubeAPI:
    def __init__(self, email, password, refresh_token=None):
        self.email = email
        self.password = password
        self.token = None
        self.user_id = None
        self.refresh_token = refresh_token

    def login(self):
        data = json.dumps({"email": self.email, "password": self.password}).encode()
        req = urllib.request.Request(
            f"{BASE_URL}/api/v1/login",
            data=data,
            headers={**APP_HEADERS, "Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            resp = json.loads(r.read())
            d = resp.get("data", resp)
            self.token = d.get("access_token")
            self.refresh_token = d.get("refresh_token")
            _LOGGER.debug("Signed in with the password")
            user = d.get("user", {})
            self.user_id = user.get("id") if isinstance(user, dict) else None
            return self.token is not None

    def refresh(self):
        """A new access token from the stored refresh token. False if that is not possible."""
        if not self.refresh_token:
            return False
        req = urllib.request.Request(
            f"{BASE_URL}/api/v1/token/refresh",
            data=json.dumps({"audience": "app_access", "provider": "jwt"}).encode(),
            headers={**APP_HEADERS, "Content-Type": "application/json",
                     "Authorization": f"Bearer {self.refresh_token}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                resp = json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403):
                return False
            raise
        self.token = resp.get("data", resp).get("token")
        _LOGGER.debug("Renewed the access token without the password: %s", bool(self.token))
        return bool(self.token)

    def connect(self):
        """Get a usable access token. A password sign-in makes Petcube e-mail the owner, so it is the last resort."""
        return self.refresh() or self.login()

    def _headers(self):
        return {
            **APP_HEADERS,
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }

    def get_devices(self):
        endpoints = []
        if self.user_id:
            endpoints.append(f"{BASE_URL}/api/v1/users/{self.user_id}/petcubes")
        endpoints.append(f"{BASE_URL}/api/v1/petcubes")

        for url in endpoints:
            try:
                req = urllib.request.Request(url, headers=self._headers())
                with urllib.request.urlopen(req, timeout=10) as r:
                    raw = r.read()
                    if not raw:
                        continue
                    resp = json.loads(raw)
                    devices = resp.get("data", resp)
                    if isinstance(devices, list) and len(devices) > 0:
                        return devices
            except urllib.error.HTTPError:
                continue
        return []

    def get_device(self, device_id):
        url = f"{BASE_URL}/api/v1/petcubes/{device_id}"
        req = urllib.request.Request(url, headers=self._headers())
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                resp = json.loads(r.read())
                return resp.get("data", resp)
        except urllib.error.HTTPError as e:
            if e.code == 401:
                self.connect()
                req = urllib.request.Request(url, headers=self._headers())
                with urllib.request.urlopen(req, timeout=10) as r:
                    resp = json.loads(r.read())
                    return resp.get("data", resp)
            raise

    def launch_treat(self, device_id, strength=66.0):
        if not self.token:
            self.connect()
        url = f"{BASE_URL}/api/v1/deviceActivity/treats/launch/{device_id}"
        data = json.dumps({"strength": strength}).encode()
        try:
            req = urllib.request.Request(url, data=data, headers=self._headers())
            with urllib.request.urlopen(req, timeout=15) as r:
                return True
        except urllib.error.HTTPError as e:
            if e.code == 401:
                # Token expiré — re-login et réessayer
                self.connect()
                req = urllib.request.Request(url, data=data, headers=self._headers())
                with urllib.request.urlopen(req, timeout=15) as r:
                    return True
            raise
