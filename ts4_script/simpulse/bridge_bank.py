# -*- coding: utf-8 -*-
"""Read-only bank reconciliation from bounded HTTP activity and the durable slot ledger."""
import re
from .bridge_policy import BridgeFailure


def transfer_status(server, scene, query):
    tid = (query.get("transferId") or [""])[0]
    if not re.fullmatch(r"[a-zA-Z0-9._:-]{1,128}", tid):
        raise BridgeFailure("invalid_id", "Нужен идентификатор перевода.", 400)
    if not scene or (query.get("expectedSaveSlot") or [scene[0]])[0] != scene[0]:
        raise BridgeFailure("scene_changed", "Это другой слот.")
    with server._turn_lock:
        receipt = server._turns.get((scene[0], scene[2], "/api/bank/transfer", tid)) or {}
        in_flight = bool(receipt and receipt.get("result") is None)
        response = (receipt.get("result") or ({}, 0))[0]
    with server.store.lock:
        bank = server.store.data.get("bank") or {}
        jstatus = (bank.get("transferJournal", {}).get(tid) or {}).get("status")
        processed = tid in (bank.get("processedKeys") or [])
    status = {"completed":"confirmed", "review":"held", "rolledBack":"rolled_back"}.get(jstatus)
    if not status:
        if processed or response.get("ok"):
            status = "confirmed"
        elif in_flight:
            status = "pending"
        elif jstatus == "pending" or response.get("reviewRequired"):
            status = "held"
        elif response and response.get("status") != "pending":
            status = "rolled_back" if response.get("rolledBack") else "rejected"
        else:
            status = "not_found"
    return {"ok": True, "transferId": tid, "status": status, "error": response.get("error")}



ROUTES = ('/api/bank/transfer', '/api/bank/loan_take', '/api/bank/loan_pay')

def handle(self, parent, path, body, parsed, game, scene, active_name, game_time, lot_name):
    if path == "/api/bank/transfer":
        try:
            amt = int(body.get("amount") or 0)
        except Exception:
            amt = 0
        target_id = str(body.get("simId") or "").strip()
        tkey = str(body.get("transferId") or "").strip()
        if not tkey:
            import uuid
            tkey = "tr-" + uuid.uuid4().hex[:10]
        f_res = parent._run_on_main(
            lambda: parent.bridge.transfer_household_funds(target_id, amt, transfer_key=tkey, game_time=game_time)
        )
        if not (f_res and f_res.get("ok")):
            self._send_json(dict(f_res or {"ok": False, "error": "Не удалось выполнить перевод."}, transferId=tkey))
            return
        tx = f_res.get("tx")
        if not tx and not f_res.get("duplicate"):
            tx = parent.store.record_bank_transfer(
                transfer_key=tkey,
                sim_id=target_id,
                person=f_res.get("recipientName") or body.get("person") or "Сим",
                amount=amt,
                game_time=game_time,
                balance_after=f_res.get("funds"),
                title=body.get("title") or "Перевод симу",
            )
        self._send_json({
            "ok": True,
            "transferId": tkey, "duplicate": bool(f_res.get("duplicate")),
            "tx": tx,
            "funds": f_res.get("funds"),
            "reaction": f_res.get("reaction"),
            "recipientName": f_res.get("recipientName"),
            "recipientOnLot": bool(f_res.get("recipientOnLot")),
            "friendshipDelta": f_res.get("friendshipDelta", 0),
        })
        return

    if path in ("/api/bank/loan_take", "/api/bank/loan_pay"):
        self._send_json({"ok": False, "error": "Операция отключена — используйте реальные переводы бюджета семьи."})
        return
