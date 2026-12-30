"""Dispatch for bespoke equipment commands."""

import argparse
from collections.abc import Callable

from . import defibrillators, heating, kitchen_fridges, lifts
from .equipment_common import handlers
from .equipment_specs_lifts_boilers import SPECS
from .store import Store

Handlers = dict[str, Callable[[], object]]


def bespoke_equipment_handlers(store: Store, actor: str, args: argparse.Namespace) -> Handlers:
    merged = handlers(SPECS, (lifts, heating, kitchen_fridges, defibrillators), store, actor, args)
    merged["boiler-service"] = lambda: heating.record_service(
        store, actor, args.boiler_id, serviced_on=args.serviced_on, note=args.note or ""
    )
    merged["defibrillator-consumables"] = lambda: defibrillators.replace_consumables(
        store,
        actor,
        args.defibrillator_id,
        pads_expire_on=args.pads_expire_on,
        battery_expire_on=args.battery_expire_on,
        note=args.note or "",
    )
    return merged
