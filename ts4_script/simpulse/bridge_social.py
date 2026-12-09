# -*- coding: utf-8 -*-
"""Local API: social."""
from .bridge_policy import BridgeFailure


ROUTES = ('/api/social/post', '/api/social/like', '/api/social/comment')

def handle(self, parent, path, body, parsed, game, scene, active_name, game_time, lot_name):
    if path == "/api/social/post":
        if parent.backend:
            b_res = parent.backend.post("/api/feed/post", {
                "autoReplies": bool(parent.store.data["settings"].get("autoReplies", True)), "author": active_name,
                "turnId": body["turnId"], "authorId": game.get("activeSim", {}).get("id", ""),
                "lot": lot_name,
                "text": body.get("text", ""),
                "tab": body.get("tab", "for_you"),
                "imageUrl": body.get("imageUrl"),
                "contacts": game.get("contacts", [])[:5],
            }, timeout=5.0)
            self._check_backend_operation(b_res)
            if b_res and b_res.get("ok"):
                parent._backend_cache["ts"] = 0
                self._send_json(b_res)
                return
        post = parent.store.create_social_post(active_name, lot_name, body.get("text", ""))
        self._send_json({"ok": True, "post": post})
        return

    if path == "/api/social/like":
        if parent.backend:
            b_res = parent.backend.post("/api/feed/like", {"postId": body.get("postId")}, timeout=3.0)
            if b_res and b_res.get("ok"):
                parent._backend_cache["ts"] = 0
                self._send_json(b_res)
                return
        self._send_json({"ok": False})
        return

    if path == "/api/social/comment":
        if parent.backend:
            b_res = parent.backend.post("/api/feed/comment", {"turnId": body.get("turnId"), "postId": body.get("postId"), "author": active_name, "authorId": scene[2], "autoReplies": bool(parent.store.data["settings"].get("autoReplies", True)), "text": body.get("text", "")}, timeout=5.0)
            self._check_backend_operation(b_res)
            if b_res and b_res.get("ok"):
                parent._backend_cache["ts"] = 0
                self._send_json(b_res)
                return
        self._send_json({"ok": False})
        return
