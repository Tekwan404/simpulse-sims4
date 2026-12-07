# -*- coding: utf-8 -*-
try:
    import sims4.commands
    IN_TS4 = True
except Exception:
    IN_TS4 = False


def register_commands(runtime):
    if not IN_TS4:
        return

    @sims4.commands.Command("simpulse.status", command_type=sims4.commands.CommandType.Live)
    def _cmd_status(_connection=None):
        output = sims4.commands.CheatOutput(_connection)
        output("SimPulse active | HTTP: 127.0.0.1:41937 | Overlay running: {}".format(
            runtime.launcher._proc is not None and runtime.launcher._proc.poll() is None
        ))

    @sims4.commands.Command("simpulse.launch", command_type=sims4.commands.CommandType.Live)
    def _cmd_launch(_connection=None):
        output = sims4.commands.CheatOutput(_connection)
        ok = runtime.launcher.launch()
        output("SimPulse overlay launch: {}".format("OK" if ok else "NOT FOUND"))

    @sims4.commands.Command("simpulse.call", command_type=sims4.commands.CommandType.Live)
    def _cmd_call(_connection=None):
        import time
        from simpulse import ru_grammar
        output = sims4.commands.CheatOutput(_connection)
        snap = runtime.bridge.get_snapshot()
        contacts = snap.get("contacts", [])
        caller = contacts[0] if contacts else {"id": "demo_elena", "name": "Елена Соколова", "firstName": "Елена", "gender": "female", "accent": "#ec6b8a"}
        ev_id = "cmd_call_{}".format(int(time.time() * 10))
        runtime.store.push_event("incoming_call", {"caller": caller, "eventId": ev_id})
        runtime.bridge.show_native_notification(ev_id, ru_grammar.sim_called(caller), "Входящий звонок SimPulse.", sim_id=caller.get("id"))
        output("SimPulse demo incoming call triggered: {}".format(caller.get("name")))

    @sims4.commands.Command("simpulse.menu", command_type=sims4.commands.CommandType.Live)
    def _cmd_menu(_connection=None):
        output = sims4.commands.CheatOutput(_connection)
        snap = runtime.bridge.get_snapshot()
        contacts = snap.get("contacts", [])
        target = contacts[0] if contacts else None
        if target:
            runtime.store.push_event("open_sim_menu", {"sim": target})
            output("SimPulse sim menu opened for: {}".format(target.get("name")))
        else:
            output("SimPulse: no contacts found")
