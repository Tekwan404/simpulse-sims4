"""Pure regressions; no game import, user folders, provider calls or external network."""
import importlib
import json
import pathlib
import sys
import tempfile
import threading
import types
import unittest
from unittest.mock import patch

SRC = pathlib.Path(__file__).resolve().parents[1] / "ts4_script" / "simpulse"
pkg = types.ModuleType("simpulse")
pkg.__path__ = [str(SRC)]
# Load the four business modules without executing the TS4 boot hooks.
with patch.dict(sys.modules, {"simpulse": pkg}):
    for k in list(sys.modules):
        if k.startswith("simpulse."):
            del sys.modules[k]
    state = importlib.import_module("simpulse.state")
    game = importlib.import_module("simpulse.game_bridge")
    visit = importlib.import_module("simpulse.visits")
    ww = importlib.import_module("simpulse.ww_integration")
N = types.SimpleNamespace


class Funds:
    def __init__(self, value):
        self.money = value
        self.credit_fail = False

    def add(self, n, *_):
        if self.credit_fail:
            raise OSError("test credit unavailable")
        self.money += n

    def try_remove(self, n, *_):
        self.money -= n
        return True


class GameRegression(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.store = state.SimPulseStore.for_slot("slot-1", self.root)
        self.bridge = game.GameBridge(self.store)
        self.a = N(sim_id=10, household=N(id=1, funds=Funds(1000)))
        self.b = N(sim_id=20, household=N(id=2, funds=Funds(100)), first_name="B", last_name="T")

    def send(self, key="op"):
        return self.bridge._transfer_live_balances(self.a, self.b, 250, key, 0, 0, "12:30")

    def balances(self):
        return [s.household.funds.money for s in (self.a, self.b)]

    def test_real_budget_default_off_and_legacy_flag_not_consent(self):
        self.store.data["settings"]["bankLiveMode"] = True
        self.assertFalse(self.send()["ok"])
        self.assertEqual(self.balances(), [1000, 100])

    def test_success_and_retry_after_reload_exactly_once(self):
        self.store.update_settings({"bankTransfersEnabled": True})
        self.assertTrue(self.send()["ok"])
        self.assertEqual(self.balances(), [750, 350])
        self.store = self.bridge.store = state.SimPulseStore.for_slot("slot-1", self.root)
        result = self.send()
        self.assertTrue(result["duplicate"])
        self.assertEqual(result["tx"]["transferKey"], "op")
        self.assertEqual(len(self.store.data["bank"]["transactions"]), 1)
        self.assertEqual(self.balances(), [750, 350])

    def test_failed_credit_compensates_without_receipt(self):
        self.store.update_settings({"bankTransfersEnabled": True})
        self.b.household.funds.credit_fail = True
        self.assertTrue(self.send()["rolledBack"])
        self.assertEqual(self.balances(), [1000, 100])
        self.assertEqual(self.store.data["bank"]["transactions"], [])
        self.assertTrue(self.send()["rolledBack"])

    def test_uncertain_compensation_blocks_second_transfer(self):
        self.store.update_settings({"bankTransfersEnabled": True})
        self.a.household.funds.credit_fail = self.b.household.funds.credit_fail = True
        self.assertTrue(self.send()["reviewRequired"])
        self.assertTrue(self.send("new-id")["reviewRequired"])
        self.assertEqual(self.balances(), [750, 100])

    def test_no_debit_if_pending_intent_cant_persist(self):
        self.store.data["settings"]["bankTransfersEnabled"] = True
        with patch.object(self.store, "save", side_effect=OSError("no space")):
            self.assertFalse(self.send()["ok"])
        self.assertEqual(self.balances(), [1000, 100])

    def test_slots_never_import_legacy_or_cross_write(self):
        pathlib.Path(self.root, "state.json").write_text(json.dumps({"bios": {"1": "legacy"}}))
        self.store.save_bio("1", "Alice")
        other = state.SimPulseStore.for_slot("slot-2", self.root)
        self.assertNotIn("1", other.data["bios"])
        self.assertEqual(state.SimPulseStore.for_slot("slot-1", self.root).data["bios"]["1"], "Alice")
        for bad in (None, "../x", "", "slot/1"):
            with self.assertRaises(ValueError):
                state.SimPulseStore.for_slot(bad, self.root)

    def test_corruption_recovery_preserves_original(self):
        self.store.save_bio("1", "first")
        self.store.save_bio("1", "second")
        p = pathlib.Path(self.store.state_path)
        p.write_bytes(b"corrupt")
        restored = state.SimPulseStore.for_slot("slot-1", self.root)
        self.assertEqual(restored.data["bios"]["1"], "first")
        self.assertIsNotNone(restored.recovery_notice)
        self.assertEqual(next(p.parent.glob("*.corrupt-*")).read_bytes(), b"corrupt")

    def test_timer_once_across_polling_and_restart(self):
        with patch.object(state.time, "time", return_value=100):
            self.store.create_timer("ONE", 1)
        for t in (101, 130, 159.01):
            self.assertTrue(self.store.timer_snapshot(t)[0]["active"])
        self.assertEqual(self.store.timer_snapshot(160)[0]["remainingSec"], 0)
        self.assertEqual(len(self.store.pop_events()), 1)
        self.store.timer_snapshot(165)
        self.assertEqual(self.store.pop_events(), [])
        again = state.SimPulseStore.for_slot("slot-1", self.root)
        self.assertFalse(again.timer_snapshot(260)[0]["active"])
        self.assertEqual(again.pop_events(), [])

    def test_invites_at_midnight_negation_and_future(self):
        clk = {"absDay": 3, "hour": 0, "minute": 15}
        for m in ("У меня новый телефон", "Я вернулся домой", "Не приходи завтра"):
            self.assertIsNone(visit.parse_invitation(m, clk))
        now = visit.parse_invitation("Приходи сейчас", clk)
        self.assertEqual((now["timeLabel"], now["isImmediate"]), ("00:15", True))
        future = visit.parse_invitation("Приходи завтра", clk)
        self.assertEqual((future["targetAbsDay"], future["isImmediate"]), (4, False))
        for m in ("Не могу, я буду на работе", "Хорошо, но не сегодня", "Может быть"):
            self.assertFalse(visit.did_sim_accept_invitation(m, {"visitAccepted": True}))
        self.assertTrue(visit.did_sim_accept_invitation("Конечно, приду!"))

    def test_queued_is_not_completion_cancel_does_not_confirm(self):
        SI = N(finishing_type=2)
        SI.register_on_finishing_callback = lambda cb: setattr(SI, "callback", cb)
        FT = N(NATURAL=1)
        fixture = {"interactions": types.ModuleType("interactions"),
                   "interactions.utils": types.ModuleType("interactions.utils"),
                   "interactions.utils.finishing_type": N(FinishingType=FT)}
        with patch.dict(sys.modules, fixture):
            result = self.bridge._track_queued_action("A", "B", "hug", "fixture", SI)
            self.assertTrue(result["queued"])
            self.assertFalse(result["confirmed"])
            SI.callback()
            self.assertEqual(self.bridge.get_previous_action_outcome("A", "B")["status"], "cancelled")
            self.bridge._track_queued_action("A", "B", "hug", "fixture", SI)
            SI.finishing_type = FT.NATURAL
            SI.callback()
            self.assertTrue(self.bridge.get_previous_action_outcome("A", "B")["confirmed"])
            self.assertFalse(self.bridge._track_queued_action("A", "B", "joke", "fixture", None)["confirmed"])

    def test_ww_slow_provider_queued_and_stale_result_discarded(self):
        a,b = (N(sim_id=i,first_name="T",last_name="S",is_female=False) for i in [1,2])
        self.store.data["settings"]["wickedWhimsEnabled"] = True
        gate, done = threading.Event(), threading.Event()
        def fake_post(*args, **kwargs):
            gate.wait(1)
            done.set()
            return {"ok": True, "mode":"ai", "text": "OK"}
        watch = ww.WickedWhimsSceneWatcher(self.bridge, self.store, N(post=fake_post))
        with patch.dict(sys.modules, {"services": N(client_manager=lambda: N(get_first_client=lambda:N(active_sim_info=a)))}), patch.object(ww, "is_wickedwhims_installed", return_value=True), patch.object(ww,"_get_ww_active_scene_participants", return_value=[a,b]), patch.object(self.bridge,"_read_age_info",return_value={"ageKey":"ADULT","isAdult":True}), patch.object(self.bridge,"evaluate_romantic_eligibility",return_value={"intimateAllowed":True}):
            watch.poll()
            self.assertFalse(done.is_set())
            watch.stop_scene()
            gate.set()
            self.assertTrue(done.wait(2))
            self.store.data["settings"]["wickedWhimsEnabled"] = False
            watch._last_poll_ts = 0
            watch.poll()
            self.assertEqual(self.store.pop_events(), [])
            watch.backend = None
            self.store.data["settings"]["wickedWhimsEnabled"] = True
            watch._last_poll_ts = 0
            watch.poll()
            self.assertEqual(self.store.pop_events(), [])  # never invent speech when provider unavailable
            watch.backend = N(post=fake_post)
            watch._last_poll_ts = watch._last_line_ts = 0
            watch.poll()
            while True:
                queued = watch._results.get(timeout=2)
                if queued[0] == watch._generation:
                    break
            watch._results.put(queued)
            watch._last_poll_ts = 0
            watch.poll()
            event = self.store.pop_events()[0]
            self.assertEqual((event["type"],event["payload"]["bubble"]["text"]), ("autonomous_bubble","OK"))

    def test_group_outcomes_private_and_queued_not_failed(self):
        members = [{"id": "1", "name": "First"}, {"id": "2", "name": "Second"}]
        contexts = {"1": {"actionOutcome": {"action":"hug", "confirmed":False, "queued":True, "status":"queued"}},
                    "2": {"actionOutcome": {}}}
        res = self.store.send_lot_say(members, "Привет", "A", "12:00", "Park", contexts_by_target=contexts,
                                      active_sim_id="A", ai_replies=[
                                          {"simId": "1","mode":"ai","text":"Первый ответ"},
                                          {"simId": "2","mode":"ai","text":"Второй ответ"}])
        one, two = res["bubbles"]
        self.assertTrue(one["actionQueued"])
        self.assertEqual(one["actionFailedReason"], "")
        self.assertEqual(one["actionStatus"], "queued")
        self.assertFalse(two["actionQueued"])
        self.assertIsNone(two["actionAttempted"])
        self.assertNotEqual(one["text"],two["text"])

    def test_delete_own_photo_scoped_original_only(self):
        f = "cap_" + "a" * 32 + ".jpg"
        targets = []
        for slot in ("slot-1", "slot-2"):
            folder = pathlib.Path(self.root, "slots", slot, "photos")
            folder.mkdir(parents=True, exist_ok=True)
            targets.append(folder / f)
            targets[-1].write_bytes(b"fixture")
        photo = self.store.capture_demo_photo("photo", "lot", "time", [], f)
        self.assertTrue(self.store.photo_action(photo["id"], "delete")["ok"])
        self.assertFalse(targets[0].exists())
        self.assertTrue(targets[1].exists())

    def test_unavailable_live_lot_and_unknown_family_fail_closed(self):
        with patch.object(game, "IN_TS4", True), patch.object(game, "services", N(client_manager=lambda:N(get_first_client=lambda:None)), create=True):
            self.assertFalse(self.bridge.check_lot_targets([{"id":"20"}])["ok"])
        a = N(sim_id=1, age="ADULT")
        b = N(sim_id=2, age="ADULT")
        self.assertFalse(self.bridge.evaluate_romantic_eligibility(a,b)["romanticAllowed"])
        self.assertIsNone(self.bridge.detect_requested_action("Не обнимай меня"))

    def test_only_explicit_fixture_gets_examples(self):
        for slot in ("slot-2", None):
            disk = state.SimPulseStore(data_dir=self.root, slot_id=slot)
            for k in ("diary","rooms","socialPosts","timers"):
                self.assertEqual(disk.data[k], [])
            self.assertFalse(any(disk.data["notes"].values()))
            self.assertFalse(game.GameBridge(disk).get_snapshot()["activeSim"])
        fixture = state.SimPulseStore.for_slot("fixture", self.root)
        self.assertTrue(fixture.data["diary"][0]["isDemo"])
        self.assertTrue(game.GameBridge(fixture).get_snapshot()["contacts"])
        self.store.data["rooms"] = fixture.data["rooms"] + [{"id":"player-room", "name":"KEEP"}]
        self.store.data["notes"] = dict(fixture.data["notes"], lot="custom")
        self.store.save()
        again = state.SimPulseStore.for_slot("slot-1", self.root)
        self.assertEqual([x["id"] for x in again.data["rooms"]], ["player-room"])
        self.assertEqual(again.data["notes"], {"world":"","lot":"custom","household":""})

    def test_actor_isolation_in_chat_lot_visits_and_groups(self):
        targets=[{"id":"20","name":"B"},{"id":"30","name":"C"}]
        def chat(actor, msg, group=False):
            return self.store.send_chat_message("grp-test" if group else "dm_20", targets if group else targets[:1], "П",group,
                msg,actor,"12:00","Lot",active_sim_id=actor,ai_reply={"mode":"ai","text":"reply "+msg,"responder":targets[0]})
        self.assertTrue(chat("10","alice")["ok"]); self.assertTrue(chat("12","charlie")["ok"])
        self.assertEqual([m["text"] for m in chat("12","second")["thread"]["messages"]],
                         ["charlie","reply charlie","second","reply second"])
        chat("10","secret-group",True)
        self.assertFalse(chat("12","other-group",True)["ok"])
        for actor, msg, participants in (("10","group-lot",targets),("10","local-a",targets[:1]),("12","local-b",targets[:1])):
            self.assertTrue(self.store.send_lot_say(participants,msg,actor,"00:15","Home",active_sim_id=actor,
                ai_replies=[{"simId":p["id"], "mode":"ai","text":msg+p["id"]} for p in participants])["ok"])
        got = [m["text"] for m in self.store.get_pair_history("20",20,active_sim_id="10")]
        self.assertCountEqual(got, ["alice","reply alice","local-a","local-a20"])
        self.assertEqual(self.store.get_pair_history("20",20,active_sim_id="nobody"), [])
        for who in ("10","12"):
            self.store.upsert_scheduled_visit({"hostSimId":who,"simId":"20","threadId":"dm_20","id":"visit"+who})
        self.assertEqual(len(self.store.get_active_visits_for_sim("20",active_sim_id="10")),1)
        msg=self.store.append_thread_system_message("dm_20","plan",visit_id="visit12")
        self.assertEqual((msg["activeSimId"], msg["threadId"]),("12","dm_20"))

    def test_empty_invalid_or_partial_model_reply_never_writes_history(self):
        targets=[{"id":"20","name":"B"}, {"id":"30","name":"C"}]
        for rows in ([],[{"simId":"20","mode":"ai","text":"valid but partial"}],
                    [{"simId":"20","mode":"fallback","text":"guess"}], [{"simId":"20","mode":"ai","text":"  "}]):
            res=self.store.send_lot_say(targets, "X","A","","",active_sim_id="10",ai_replies=rows)
            self.assertFalse(res["ok"])
        res=self.store.send_chat_message("dm_20",targets[:1],"",False,"X","A","","",active_sim_id="10",
            ai_reply={"mode":"fallback","text":"invalid"})
        self.assertFalse(res["ok"])
        self.assertFalse(self.store.data["diary"] or self.store.data["threads"])
        self.assertEqual(self.store.revision, 0)
        self.store.save_bio("20", "new")
        self.assertEqual(self.store.revision, 1)

    def test_quarantined_ledger_holds_even_on_next_restart(self):
        self.store.save()
        path=pathlib.Path(self.store.state_path)
        path.write_text('{"bank":{"transferJournal":"bad"}}')
        first=state.SimPulseStore.for_slot("slot-1", self.root)
        second=state.SimPulseStore.for_slot("slot-1", self.root)
        self.assertTrue(first.data["bank"]["needsReview"])
        self.assertTrue(second.data["bank"]["needsReview"])
        self.assertTrue(list(path.parent.glob("*.corrupt-*")))

    def test_mode_requires_a_real_signal_and_diagnostics_do_not_write_private_text(self):
        self.assertIsNone(self.bridge._live_mode(N(),N()))
        self.assertFalse(self.bridge._live_mode(N(),N(is_in_build_buy=True)))
        self.assertTrue(self.bridge._live_mode(N(game_mode=N(name="LIVE")),N()))
        self.bridge.log_diagnostic("ai","chat","timeout","private transcript","sensitive",{"token":"secret"})
        path=pathlib.Path(self.store.data_dir)/"diagnostics.log"
        entry=json.loads(path.read_text())
        self.assertEqual(entry["reasonCode"],"timeout")
        self.assertNotIn("sensitive",path.read_text())
        self.assertNotIn("secret",path.read_text())

    def test_visit_requires_same_host_and_lot_even_after_restart(self):
        host=N(sim_id=10,household=N(home_zone_id=50))
        zone=N(id=50)
        fake=N(current_zone=lambda:zone,client_manager=lambda:N(get_first_client=lambda:N(active_sim_info=host)))
        v={"hostSimId":"10","destinationType":"current_lot","zoneId":"50"}
        with patch.object(game,"IN_TS4",True), patch.object(game,"services",fake):
            self.assertTrue(self.bridge._visit_context_matches(v))
            zone.id=51
            self.assertFalse(self.bridge._visit_context_matches(v))
            self.assertFalse(self.bridge._visit_context_matches(dict(v,destinationType="home")))
            zone.id=50; host.sim_id=11
            self.assertFalse(self.bridge._visit_context_matches(v))
