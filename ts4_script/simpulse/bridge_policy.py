# -*- coding: utf-8 -*-
"""Session boundary and receipts for Python's loopback bridge; no TS4 imports."""
import hashlib
import hmac
import json


class BridgeFailure(Exception):
    def __init__(self, reason, message, status=409):
        super().__init__(message)
        self.reason, self.status = reason, status


def is_authorized(headers, port, token, api=True):
    authority = "127.0.0.1:" + str(port)
    origin = headers.get("Origin")
    return (headers.get("Host", "") == authority
            and (origin is None or origin == "http://" + authority)
            and (not api or hmac.compare_digest(headers.get("X-SimPulse-Bridge", "").encode(), token.encode())))


def turn_digest(body):
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def reserve_effect(store, key, digest):
    """Persist intent BEFORE a gameplay effect. Ambiguous crash outcomes are never replayed."""
    name = hashlib.sha256(json.dumps(key).encode()).hexdigest()
    with store.lock:
        journal = store.data.setdefault("effectReceipts", {})
        existing = journal.get(name)
        if existing:
            if existing["digest"] != digest:
                raise BridgeFailure("id_conflict", "Идентификатор уже использован для другого запроса.")
            if existing.get("status") == "completed":
                return name, {"ok": True, "duplicate": True, "turnId": key[-1]}
            raise BridgeFailure("review_required", "Предыдущая попытка не подтверждена. Сверьте результат в игре; действие не повторено.")
        journal[name] = {"digest": digest, "status": "reserved"}
        store.save()
    return name, None


def finish_effect(store, name, successful):
    if not name:
        return
    with store.lock:
        journal = store.data["effectReceipts"]
        journal[name]["status"] = "completed" if successful else "review"
        store.save()
