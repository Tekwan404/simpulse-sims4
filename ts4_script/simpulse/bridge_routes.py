# -*- coding: utf-8 -*-
"""Auth and save binding happen once in the HTTP adapter, before this table."""
from . import bridge_relationships, bridge_visits, bridge_chat, bridge_lot, bridge_calls, bridge_social, bridge_bank

_POST = {}
for module in (bridge_relationships, bridge_visits, bridge_chat, bridge_lot, bridge_calls, bridge_social, bridge_bank, ):
    for path in module.ROUTES:
        if path in _POST:
            raise RuntimeError("Duplicate SimPulse route: " + path)
        _POST[path] = module.handle

def post_handler(path):
    return _POST.get(path)
