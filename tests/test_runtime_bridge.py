"""SimPulse bridge contract. Only temporary saves, simulated actors and loopback."""
import copy
import http.client
import json
import os
import pathlib
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ts4_script"))
import simpulse
from simpulse.backend_client import BackendClient, backend_token
from simpulse.http_server import SimPulseHTTPServer, BridgeFailure
from simpulse.state import SimPulseStore


class QueueTest(unittest.TestCase):
    def test_expired_unstarted_work_is_never_run(self):
        r = simpulse.SimPulseRuntime()
        effects = []
        with patch.object(simpulse, "IN_TS4", True):
            with self.assertRaises(BridgeFailure) as error:
                r.run_on_main_thread(lambda: effects.append(1), timeout=.001)
            self.assertEqual(error.exception.reason, "main_timeout")
            r.drain_main_queue()
            self.assertEqual(effects, [])

    def test_started_timeout_reports_pending_and_runs_only_once(self):
        r = simpulse.SimPulseRuntime()
        started, release = threading.Event(), threading.Event()
        effects, statuses = [], []
        def effect():
            started.set(); release.wait(2); effects.append(1)
        def request():
            try:
                r.run_on_main_thread(effect, timeout=.08)
            except BridgeFailure as exc:
                statuses.append(exc.status)
        with patch.object(simpulse, "IN_TS4", True):
            worker = threading.Thread(target=request)
            worker.start()
            for _ in range(100):
                if not r._main_queue.empty():
                    break
                time.sleep(.001)
            sim = threading.Thread(target=r.drain_main_queue)
            sim.start()
            self.assertTrue(started.wait(1))
            worker.join(1)
            release.set(); sim.join(1); worker.join(1); r.drain_main_queue()
        self.assertEqual(statuses, [202])
        self.assertEqual(effects, [1])

    def test_identity_fail_closed_and_uses_actual_slot(self):
        r = simpulse.SimPulseRuntime()
        services = Mock()
        services.get_persistence_service.return_value.get_save_slot_proto_buff.return_value.slot_id = 7
        services.current_zone.return_value.id = 42
        services.current_zone.return_value.is_zone_running = True
        services.client_manager.return_value.get_first_client.return_value.active_sim_info.sim_id = 12
        with patch.object(simpulse, "IN_TS4", True), patch.object(simpulse, "services", services, create=True):
            self.assertEqual(r._identity()[:3], ("slot-7","42","12"))
            services.get_persistence_service.return_value.get_save_slot_proto_buff.return_value.slot_id = 0
            self.assertIsNone(r._identity())
        self.assertFalse(r.overlay_ready())

    def test_backend_pairing_stable_and_private_to_exact_origin(self):
        with tempfile.TemporaryDirectory() as d:
            first = backend_token(d)
            self.assertEqual(len(first), 64)
            self.assertEqual(backend_token(d), first)
            client = BackendClient(slot_id="slot-7", token=first)
            self.assertFalse(client.set_base_url("https://example.invalid"))
            self.assertFalse(client.set_base_url("http://127.0.0.1:8080"))
            self.assertEqual(client.base_url, "http://127.0.0.1:41938")
            client.get = lambda *a, **k: {"ok": True}
            self.assertFalse(client.health()["connected"])
            client.get = lambda *a, **k: {"ok": True, "service":"SimPulse Backend", "apiVersion":1}
            self.assertTrue(client.health()["connected"])


class FakeBridge:
    def __init__(self):
        self.actor = "11"
        self.effects = []
    def get_snapshot(self):
        return {"activeSim":{"id":self.actor,"name":"Игрок"}, "clock":{"hour":0,"minute":0},
                "lot":{"name":"Дом"}, "contacts":[]}
    def get_approach_state(self): return {}
    def get_phone_call_state(self): return {}
    def check_lot_targets(self, targets):
        return {"valid":list(targets),"departed":[]}
    def ensure_sims_chatting(self, sim_id, force=False): return {"ok":True}
    def detect_requested_action(self, txt): return None
    def get_live_dialogue_context(self, sid):
        return {"activeSim":self.get_snapshot()["activeSim"],
                "targetSim":{"id":sid,"name":sid,"onLot":True},
                "conversationState":{"label":"context-" + sid}}
    def log_diagnostic(self,*args,**kwargs): pass
    def restore_speed_after_input(self): pass
    def show_native_notification(self,*args,**kwargs): pass
    def apply_relationship_delta(self, sid, fd, rd):
        self.effects.append((self.actor,sid)); return {"appliedFriendshipDelta":fd,"appliedRomanceDelta":rd}
    def transfer_household_funds(self, sid, amount, **kwargs):
        self.effects.append((self.actor,sid)); return {"ok":True,"funds":78}


class BridgeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = SimPulseStore.for_slot("slot-7", self.tmp.name)
        self.bridge = FakeBridge()
        self.current = ("slot-7","3","11","1")
        self.s = SimPulseHTTPServer(self.store, self.bridge, self.tmp.name, port=0,
                                    token="x"*64, scene_reader=lambda:self.current,
                                    scene_validator=lambda s:s==self.current,
                                    capture_dir=self.tmp.name)
        self.assertTrue(self.s.start())
        self.port = self.s._server.server_address[1]
    def tearDown(self):
        self.s.stop()
        self.tmp.cleanup()
    def req(self, path, body=None, token=True):
        h = {"Content-Type":"application/json"}
        if token: h["X-SimPulse-Bridge"] = self.s.token
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        conn.request("GET" if body is None else "POST", path,
                     body=json.dumps(body).encode() if body is not None else None, headers=h)
        reply = conn.getresponse(); raw=reply.read(); status=reply.status; conn.close()
        return status, json.loads(raw) if raw.startswith(b"{") else None

    def test_heartbeat_and_state_contract(self):
        self.assertFalse(self.s.overlay_ready())
        self.assertEqual(self.req("/api/state",token=False)[0],403)
        self.assertEqual(self.req("/api/overlay/heartbeat",{})[0],200)
        self.assertTrue(self.s.overlay_ready())
        self.s._heartbeat -= 10
        self.assertFalse(self.s.overlay_ready())
        code, data = self.req("/api/state")
        self.assertEqual((code,data["saveSlot"],data["sceneId"]),(200,"slot-7","1"))

    def test_wrong_actor_rejected_before_action_and_files_checked(self):
        code,data=self.req("/api/bank/transfer",{"transferId":"t","expectedActorId":"12","simId":"22","amount":7})
        self.assertEqual((code,data["reasonCode"],self.bridge.effects),(409,"scene_changed",[]))
        code,data=self.req("/api/photos/capture",{"imageFile":"cap_"+"f"*32+".jpg"})
        self.assertEqual((code,data["reasonCode"]),(400,"capture_missing"))
        self.assertFalse(self.store.data["photos"])

    def test_bank_repeat_matches_receipt_and_status(self):
        post={"transferId":"test","simId":"22","amount":7}
        self.assertTrue(self.req("/api/bank/transfer",post)[1]["ok"])
        self.assertTrue(self.req("/api/bank/transfer",post)[1]["ok"])
        self.assertEqual(self.bridge.effects,[("11","22")])
        self.assertEqual(self.req("/api/bank/status?transferId=test&expectedSaveSlot=slot-7")[1]["status"],"confirmed")
        self.assertEqual(self.req("/api/bank/transfer",dict(post,amount=9))[0],409)

    def test_lot_uses_separate_contexts_and_checks_actor_before_delayed_effects(self):
        req={"turnId":"lot-1","targets":[{"id":"22"},{"id":"33"}],"text":"Привет"}
        def provider(path, data, **kw):
            self.assertEqual(data["contextsByTarget"]["22"]["conversationState"]["label"],"context-22")
            self.assertEqual(data["contextsByTarget"]["33"]["conversationState"]["label"],"context-33")
            self.current = ("slot-7","3","12","2")
            self.bridge.actor = "12"
            return {"ok":True,"replies":[{"simId":sid,"mode":"ai","text":"Да","friendshipDelta":3} for sid in ("22","33")]}
        self.s.backend = Mock(post=provider)
        code, data = self.req("/api/lot/say",req)
        self.assertEqual((code,data["reasonCode"],self.bridge.effects),(409,"scene_changed",[]))
        self.assertEqual(self.store.data["diary"],[])

    def test_slot_check_and_history_confirmation(self):
        self.assertEqual(self.req("/api/settings",{"expectedSaveSlot":"slot-8"})[0],409)
        self.assertEqual(self.req("/api/history/clear",{})[0],400)
        self.assertEqual(self.req("/api/history/clear",{"confirmed":True})[0],503)

    def test_ai_failure_never_commits_or_queues_a_sim_action(self):
        self.s.backend = Mock()
        self.s.backend.post.return_value = {"ok":False,"code":"ai_timeout","mode":"error","text":"","error":"Время вышло"}
        self.bridge.execute_sim_action = Mock(side_effect=AssertionError("premature action"))
        self.bridge.detect_requested_action = lambda _:"hug"
        self.bridge.ensure_sims_chatting = Mock(side_effect=AssertionError("premature queue"))
        code, result = self.req("/api/lot/say",{"turnId":"no-ai","targets":[{"id":"22"}],"text":"Привет"})
        self.assertEqual((code,result.get("ok"),result.get("code")),(200,False,"ai_timeout"))
        self.assertFalse(self.bridge.execute_sim_action.called)
        self.assertFalse(self.bridge.ensure_sims_chatting.called)
        self.assertFalse(self.store.data["diary"])

    def test_delta_omits_heavy_fields_and_forces_full_after_changes(self):
        first=self.req("/api/state")[1]
        q="/api/state?since="+first["stateVersion"]+"&sinceFeed="+first["feedVersion"]
        second=self.req(q)[1]
        self.assertNotIn("threads",second)
        self.assertNotIn("socialPosts",second)
        self.assertIn("game",second)
        self.store.save_note("world","test")
        self.assertIn("threads",self.req(q)[1])

    def test_incomplete_stream_is_ephemeral_actor_scoped_and_never_committed(self):
        started, release = threading.Event(), threading.Event()
        result = []
        def generate(path, body, **kwargs):
            if body.get("stream") is True: started.set()
            release.wait(2)
            return {"ok":False,"code":"ai_invalid_reply","mode":"error","text":""}
        self.s.backend = Mock(post=generate)
        self.s.backend.get.return_value = {"ok":True,"status":"streaming","text":"Предварительно","action":"ignore"}
        post={"turnId":"stream-1","text":"Привет","participants":[{"id":"22","name":"Сим"}],"threadId":"dm_22","stream":True}
        thread=threading.Thread(target=lambda:result.append(self.req("/api/chat/send",post)))
        thread.start()
        try:
            self.assertTrue(started.wait(1))
            q="/api/chat/stream?turnId=stream-1&expectedSaveSlot="
            self.assertEqual(self.req(q+"slot-8")[0],409)
            code,draft=self.req(q+"slot-7")
            self.assertEqual((code,draft),(200,{"ok":True,"status":"streaming","text":"Предварительно"}))
            self.s.backend.get.assert_called_once_with("/api/ai/chat/stream?turnId=stream-1&actorSimId=11",timeout=1.5)
            self.assertFalse(self.store.data["diary"])
        finally:
            release.set();thread.join(2)
        self.assertEqual(result[0][1].get("code"),"ai_invalid_reply")
        self.assertEqual(self.req(q+"slot-7")[1],{"ok":True,"status":"done","text":""})
        self.assertFalse(self.store.data["diary"])

    def test_completed_lot_turn_does_not_repeat_game_effect(self):
        post={"turnId":"lot-2", "targets":[{"id":"22"}],"text":"Привет"}
        self.s.backend=Mock()
        self.s.backend.post.return_value={"ok":True,"replies":[{"simId":"22","mode":"ai","text":"Привет","friendshipDelta":2}]}
        code, result=self.req("/api/lot/say",post)
        self.assertEqual((code,result.get("ok")),(200,True),result)
        self.assertTrue(self.req("/api/lot/say",post)[1]["ok"])
        self.assertEqual(self.bridge.effects,[("11","22")])
        self.assertEqual(len(self.store.data["diary"]),1)
        self.s._turns.clear()  # drop in-flight/HTTP response cache; durable marker remains
        self.assertTrue(self.req("/api/lot/say",post)[1]["duplicate"])
        self.assertEqual(len(self.bridge.effects),1)


if __name__=="__main__":
    unittest.main()
