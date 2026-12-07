# -*- coding: utf-8 -*-
import json
import urllib.request
import urllib.error


class BackendClient(object):
    """Python 3.7 HTTP client connecting SimPulse.ts4script to SimPulse Backend (with graceful fallback)."""

    def __init__(self, base_url="http://127.0.0.1:41938"):
        self.base_url = (base_url or "http://127.0.0.1:41938").rstrip("/")
        # Bypass system proxy for localhost so VPN clients never break local bridge
        self._local_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self._default_opener = urllib.request.build_opener()

    def set_base_url(self, url):
        if url and str(url).strip():
            self.base_url = str(url).strip().rstrip("/")

    def _opener_for(self, url):
        if "127.0.0.1" in url or "localhost" in url:
            return self._local_opener
        return self._default_opener

    def get(self, path, timeout=4.0):
        url = self.base_url + path
        req = urllib.request.Request(url, method="GET")
        try:
            with self._opener_for(url).open(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception:
            return None

    def post(self, path, payload=None, timeout=24.0):
        url = self.base_url + path
        data = json.dumps(payload or {}, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        try:
            with self._opener_for(url).open(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception:
            return None

    def health(self):
        res = self.get("/api/health", timeout=1.5)
        if res and res.get("ok"):
            return {
                "connected": True,
                "aiReady": bool(res.get("aiReady", False)),
                "provider": res.get("provider", ""),
                "model": res.get("model", ""),
                "wsOnline": res.get("wsOnline", 0),
                "url": self.base_url,
            }
        return {
            "connected": False,
            "aiReady": False,
            "provider": "",
            "model": "",
            "wsOnline": 0,
            "url": self.base_url,
        }
