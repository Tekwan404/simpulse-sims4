# -*- coding: utf-8 -*-
try:
    from interactions.base.immediate_interaction import ImmediateSuperInteraction
    import services
    import sims4.resources
    _IN_TS4 = True
except Exception:
    _IN_TS4 = False
    class ImmediateSuperInteraction(object):
        pass


SIMPULSE_INTERACTION_ID = 0x9A4E7B2C1D8F3E01  # Matches SimPulse.package
OBJECT_SIM_TUNING_ID = 14965

_menu_callback = None


def set_menu_callback(cb):
    global _menu_callback
    _menu_callback = cb


class SimPulseOpenMenuInteraction(ImmediateSuperInteraction):
    def _run_interaction_gen(self, timeline):
        try:
            target = getattr(self, "target", None)
            sim = getattr(self, "sim", None)
            target_sim = target if target is not None else sim
            if _menu_callback is not None and target_sim is not None:
                _menu_callback(target_sim)
        except Exception:
            pass
        return True


_injected_ok = False


def is_injected():
    return _injected_ok


def inject_sim_affordance():
    global _injected_ok
    if not _IN_TS4:
        return False
    try:
        affordance_mgr = services.get_instance_manager(sims4.resources.Types.INTERACTION)
        obj_mgr = services.get_instance_manager(sims4.resources.Types.OBJECT)
        if affordance_mgr is None or obj_mgr is None:
            return False

        key = sims4.resources.get_resource_key(SIMPULSE_INTERACTION_ID, sims4.resources.Types.INTERACTION)
        affordance = affordance_mgr.get(key)
        if affordance is None:
            return False

        sim_key = sims4.resources.get_resource_key(OBJECT_SIM_TUNING_ID, sims4.resources.Types.OBJECT)
        sim_obj = obj_mgr.get(sim_key)
        if sim_obj is not None:
            sa_list = getattr(sim_obj, "_super_affordances", None)
            if sa_list is not None and affordance not in sa_list:
                sim_obj._super_affordances = tuple(sa_list) + (affordance,)
            _injected_ok = True

        # Also ensure all currently instanced Sims on the lot have the affordance
        try:
            sim_info_mgr = services.sim_info_manager()
            if sim_info_mgr is not None:
                for sim_inst in sim_info_mgr.instanced_sims_gen():
                    sa = getattr(sim_inst, "_super_affordances", None)
                    if sa is not None and affordance not in sa:
                        sim_inst._super_affordances = tuple(sa) + (affordance,)
        except Exception:
            pass

        return _injected_ok
    except Exception:
        return False
