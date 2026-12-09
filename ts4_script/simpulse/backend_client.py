# -*- coding: utf-8 -*-
import json
import os
import re
import secrets
import urllib.error
import urllib.request
from urllib.parse import urlsplit


def backend_token(data_dir):
    """Same local credential as a manually started backend. Never log it."""
    override = os.environ.get("SIMPULSE_SESSION_TOKEN")
    if override:
        return override
    os.makedirs(data_dir, exist_ok=True)
    path = os.path.join(data_dir, "backend.token")
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
    with open(path, "r") as f:
        token = f.read(129).strip()
    if not re.fullmatch(r"[a-fA-F0-9]{64}", token):
        raise ValueError("Invalid local backend credential")
    return token


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class BackendClient(object):
    """One immutable world identity; credentials are never forwarded off-origin."""

    def __init__(self, base_url="http://127.0.0.1:41938", slot_id=None, token=None):
        self.base_url = "http://127.0.0.1:41938"
        self.slot_id = slot_id
        self.token = token
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
        self.set_base_url(base_url)

    def set_base_url(self, url):
        try:
            u = urlsplit(str(url or "").strip())
            if (u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1")
                    and u.port == 41938 and not u.username and not u.password
                    and u.path in ("", "/") and not u.query and not u.fragment):
                self.base_url = "http://127.0.0.1:41938"
                return True
        except ValueError:
            pass
        return False

    def _request(self, method, path, payload, timeout):
        if not path.startswith("/api/"):
            return None
        headers = {"Content-Type": "application/json; charset=utf-8"}
        if self.slot_id:
            headers["X-SimPulse-Save"] = self.slot_id
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        data = json.dumps(payload or {}, ensure_ascii=False).encode("utf-8") if method == "POST" else None
        req = urllib.request.Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            with self._opener.open(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as ex:
            try:
                result = json.loads(ex.read(65536).decode("utf-8"))
            except (OSError, ValueError):
                result = {}
            return dict(result, ok=False, backendStatus=ex.code, error=result.get("error", "Сервер отклонил запрос."))
        except (OSError, ValueError) as ex:
            reason = getattr(ex, "reason", ex)
            # Refused connects never sent the body; a dropped/slow POST may already be committed.
            if method == "POST" and not isinstance(reason, ConnectionRefusedError):
                return {"ok": False, "transportUncertain": True}
            return None

    def get(self, path, timeout=4.0):
        return self._request("GET", path, None, timeout)

    def post(self, path, payload=None, timeout=24.0):
        return self._request("POST", path, payload, timeout)

    def health(self):
        res = self.get("/api/health", timeout=1.5) or {}
        connected = bool(res.get("ok") and res.get("service") == "SimPulse Backend" and res.get("apiVersion") == 1)
        return {
            "connected": connected, "aiReady": connected and bool(res.get("aiReady")),
            "provider": res.get("provider", "") if connected else "", "model": res.get("model", "") if connected else "",
            "url": self.base_url,
        }
