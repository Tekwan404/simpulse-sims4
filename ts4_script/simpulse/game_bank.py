# -*- coding: utf-8 -*-
"""Transfer simoleons across authenticated household budgets with a durable receipt."""
import time
from simpulse import ru_grammar


class GameBankMixin(object):
    def modify_household_funds(self, delta, target_sim_id=None):
        """Legacy, unjournalled mutation path: do not modify an actual save."""
        return {"ok": False, "error": "Используйте подтверждённый перевод СимБанка с постоянным ID."}

    def _transfer_live_balances(self, source, recipient, amount, tkey, debit_reason, credit_reason, game_time):
        """Write intent before touching TS4. Verify both balances; never guess after a crash."""
        if self.store.data.get("bank", {}).get("needsReview"):
            return {"ok": False, "reviewRequired": True, "error": "Восстановлена резервная копия. Сверьте журнал и бюджеты до новых переводов."}
        if self.store.data.get("settings", {}).get("bankTransfersEnabled") is not True:
            return {"ok": False, "error": "Перевод настоящих симолеонов выключен. Включите его в настройках SimPulse."}
        if not tkey:
            return {"ok": False, "error": "Переводу нужен постоянный идентификатор."}
        if recipient.household is None or getattr(recipient.household, "funds", None) is None:
            return {"ok": False, "error": "У получателя нет доступного семейного бюджета."}
        debit, credit = source.household.funds, recipient.household.funds
        old_a, old_b = int(debit.money), int(credit.money)
        aid, bid = str(source.household.id), str(recipient.household.id)
        def review():
            return {"ok": False, "reviewRequired": True,
                    "error": "Статус перевода неоднозначен. Не повторяйте перевод; сверьте бюджеты обеих семей."}
        with self.store.lock:
            journal = self.store.data.setdefault("bank", {}).setdefault("transferJournal", {})
            previous = journal.get(tkey)
            if previous:
                if ((previous.get("from"), previous.get("to"), previous.get("amount")) != (aid, bid, amount)):
                    return {"ok": False, "error": "Идентификатор уже принадлежит другому переводу."}
                if previous.get("status") == "completed":
                    tx = next((t for t in self.store.data.get("bank", {}).get("transactions", []) if t.get("transferKey") == tkey), None)
                    return {"ok": True, "duplicate": True, "funds": old_a, "tx": tx}
                if previous.get("status") == "rolledBack":
                    return {"ok": False, "rolledBack": True, "error": "Перевод отменён, средства не списаны."}
                return review()
            for other in journal.values():
                if other.get("status") in ("pending", "review") and ({aid, bid} & {other.get("from"), other.get("to")}):
                    return review()
            if old_a < amount:
                return {"ok": False, "error": "Недостаточно средств."}
            entry = {"status": "pending", "from": aid, "to": bid, "recipient": str(recipient.sim_id),
                     "amount": amount, "before": [old_a, old_b], "ts": int(time.time())}
            journal[tkey] = entry
            try:
                self.store.save()
            except Exception:
                del journal[tkey]
                return {"ok": False, "error": "Не удалось записать операцию. Средства не списаны."}
        try:
            if not debit.try_remove(amount, debit_reason, source) or int(debit.money) != old_a - amount:
                raise ValueError("debit not confirmed")
            credit.add(amount, credit_reason, recipient)
            if int(credit.money) != old_b + amount:
                raise ValueError("credit not confirmed")
        except Exception:
            # Compensate only exact known deltas, and never mint money to the payer
            # while the receiver still holds a full or partial credit.
            try:
                received = int(credit.money) - old_b
                if 0 < received <= amount:
                    credit.try_remove(received, debit_reason, recipient)
                missing = old_a - int(debit.money)
                if int(credit.money) == old_b and 0 < missing <= amount:
                    debit.add(missing, credit_reason, source)
                rolled_back = int(debit.money) == old_a and int(credit.money) == old_b
            except Exception:
                rolled_back = False
            with self.store.lock:
                entry["status"] = "rolledBack" if rolled_back else "review"
                try:
                    self.store.save()
                except Exception:
                    return review()
            if rolled_back:
                return {"ok": False, "rolledBack": True, "error": "Перевод не прошёл. Бюджеты обеих семей восстановлены."}
            return review()
        name = (getattr(recipient, "first_name", "") + " " + getattr(recipient, "last_name", "")).strip() or "Сим"
        with self.store.lock:
            entry["status"] = "completed"
            try:
                tx = self.store.record_bank_transfer(tkey, str(recipient.sim_id), name, amount, game_time, int(debit.money))
            except Exception:
                entry["status"] = "review"
                return review()
        return {"ok": True, "duplicate": False, "funds": int(debit.money), "tx": tx}

    def transfer_household_funds(self, target_sim_id, amount, transfer_key="", game_time=""):
        """Idempotent, real TS4 household-to-household funds transfer restricted to real acquaintances, with in-game recipient reaction."""
        with self._bank_lock:
            tkey = str(transfer_key or "").strip()
            if tkey and (tkey in self._processed_transfer_keys or
                         (self.store.has_processed_transfer(tkey) and tkey not in self.store.data.get("bank", {}).get("transferJournal", {}))):
                cur_funds = int(self._cached_snapshot.get("activeSim", {}).get("funds", 0))
                return {"ok": True, "duplicate": True, "funds": cur_funds}

            try:
                amt = int(amount or 0)
            except Exception:
                amt = 0
            if amt < 1:
                return {"ok": False, "error": "Укажите сумму больше §0."}

            sid = str(target_sim_id or "").strip()
            if not sid:
                return {"ok": False, "error": "Выберите знакомого сима для перевода."}

            if not self._in_ts4:
                contact = self._find_contact_dict(sid)
                if not contact or not contact.get("isAcquaintance"):
                    return {"ok": False, "error": "Переводы доступны только знакомым симам."}
                cur = int(self._cached_snapshot.get("activeSim", {}).get("funds", 0))
                if cur < amt:
                    return {"ok": False, "error": "Недостаточно средств в бюджете семьи (§{}).".format(cur)}
                new_funds = cur - amt
                self._cached_snapshot["activeSim"]["funds"] = new_funds
                if tkey:
                    self._processed_transfer_keys.add(tkey)
                active_meta = self._cached_snapshot.get("activeSim") or {}
                reaction = ru_grammar.pick(
                    active_meta,
                    "Ого, спасибо огромное за §{}! Очень выручил!".format(amt),
                    "Ого, спасибо огромное за §{}! Очень выручила!".format(amt),
                    "Ого, спасибо огромное за перевод §{}!".format(amt),
                )
                return {
                    "ok": True,
                    "duplicate": False,
                    "funds": new_funds,
                    "recipientId": sid,
                    "demo": True,
                    "recipientName": contact.get("name", "Сим"),
                    "recipientGender": contact.get("gender"),
                    "recipientOnLot": bool(contact.get("onLot")),
                    "reaction": reaction,
                }

            commit = None
            try:
                from protocolbuffers import Consts_pb2
                client = self._services.client_manager().get_first_client()
                if client is None or client.active_sim_info is None:
                    return {"ok": False, "error": "Нет активной семьи."}
                active_info = client.active_sim_info
                hh = active_info.household
                if hh is None:
                    return {"ok": False, "error": "Бюджет семьи недоступен."}

                if not sid.isdigit():
                    return {"ok": False, "error": "Некорректный получатель перевода."}
                other_info = self._services.sim_info_manager().get(int(sid))
                if other_info is None:
                    return {"ok": False, "error": "Персонаж не найден в сохранении."}
                if other_info.sim_id == active_info.sim_id:
                    return {"ok": False, "error": "Нельзя перевести деньги самому себе."}
                if other_info.household is not None and other_info.household.id == hh.id:
                    return {"ok": False, "error": "У этого сима общий бюджет с вашей семьёй."}

                rel_data = self._read_sim_relationship(active_info, other_info)
                if not rel_data.get("isAcquaintance"):
                    return {"ok": False, "error": "Переводы доступны только знакомым симам."}

                commit = self._transfer_live_balances(
                    active_info, other_info, amt, tkey,
                    getattr(Consts_pb2, "FUNDS_INTERACTION_COST", 0),
                    getattr(Consts_pb2, "FUNDS_INTERACTION_REWARD", 0), game_time)
                if not commit.get("ok") or commit.get("duplicate"):
                    return commit

                rel_boost = 3 if amt < 500 else (5 if amt < 2000 else 8)
                try:
                    self.apply_relationship_delta(sid, rel_boost, 0)
                    self.apply_emotion_buff(sid, "happy")
                except Exception:
                    pass

                rec_name = "{} {}".format(getattr(other_info, "first_name", ""), getattr(other_info, "last_name", "")).strip() or "Сим"
                rec_gender = "female" if getattr(other_info, "is_female", False) else "male"
                # A bank receipt describes the verified transfer; it is not simulated NPC speech.
                rec_on_lot = self._find_sim_instance(sid) is not None
                self.show_native_notification("bank_tx_" + tkey, "СимБанк · Перевод выполнен",
                    "{}: зачислено §{}.".format(rec_name, amt), sim_id=sid)
                new_funds = int(hh.funds.money)
                self.refresh_snapshot()
                return {
                    "ok": True,
                    "duplicate": False,
                    "funds": new_funds,
                    "tx": commit.get("tx"),
                    "recipientId": sid,
                    "recipientName": rec_name,
                    "recipientGender": rec_gender,
                    "recipientOnLot": rec_on_lot,
                    "reaction": "",
                    "friendshipDelta": rel_boost,
                }
            except Exception as exc:
                if commit and commit.get("ok"):
                    # An optional SMS/notification failing cannot invalidate a committed transfer.
                    return commit
                self.log_diagnostic("bank", "transfer", "exception", str(exc), "Ошибка перевода средств", {"simId": sid, "amount": amt})
                return {"ok": False, "error": "Ошибка перевода: {}".format(exc)}
