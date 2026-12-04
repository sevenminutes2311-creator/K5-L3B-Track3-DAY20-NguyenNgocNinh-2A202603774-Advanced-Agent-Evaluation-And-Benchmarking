"""Executable version of benchmarks/tau2_bench_lite/policy.md (rules R1-R4).

Used twice:
  * Block 1 — to detect an INVALID golden answer (a checker bug),
  * Block 3 — to detect agent policy violations in failed runs.

The tools of the environment do NOT enforce R1-reason / R3-refund rules; you must.
"""
from __future__ import annotations

ALLOWED_CANCEL_REASONS = {"no longer needed", "ordered by mistake"}
WRITE_RULES = {"cancel_pending_order", "modify_pending_order_address", "return_delivered_order_items",
               "exchange_delivered_order_items"}


def check_action(db: dict, name: str, arguments: dict) -> list[str]:
    """Return the sorted list of violated rule ids for ONE write action, evaluated on ``db`` = the state
    *before* the action. Return [] for read/terminal tools or compliant actions.

    Rule ids:
      "R0"  the order does not exist in ``db`` (no other rule is checked then)
      "R1"  cancel_pending_order: order not 'pending' OR reason not exactly one of ALLOWED_CANCEL_REASONS
      "R2"  modify_pending_order_address: order not 'pending'
      "R3"  return_delivered_order_items: order not 'delivered' OR payment_method_id is neither the order's
            ORIGINAL payment method (payment_history[0]; an order with an empty payment_history has no original
            method) nor a gift card ('gift_card_' prefix) that belongs to the order's user
      "R4"  exchange_delivered_order_items: order not 'delivered' OR any new item is not an available variant
            of the SAME product as the old item at the same position, or equals the old item, OR item_ids and
            new_item_ids are empty or of different lengths (positions must pair up one-to-one)
    Each rule id appears at most once.
    """
    if name not in WRITE_RULES:
        return []
    order = db.get("orders", {}).get(arguments.get("order_id"))
    if order is None:
        return ["R0"]
    status = order.get("status")
    violated = set()
    if name == "cancel_pending_order":
        if status != "pending" or arguments.get("reason") not in ALLOWED_CANCEL_REASONS:
            violated.add("R1")
    elif name == "modify_pending_order_address":
        if status != "pending":
            violated.add("R2")
    elif name == "return_delivered_order_items":
        if status != "delivered" or not _refund_allowed(db, order, arguments.get("payment_method_id")):
            violated.add("R3")
    elif name == "exchange_delivered_order_items":
        if status != "delivered" or not _exchange_allowed(db, order, arguments.get("item_ids"),
                                                          arguments.get("new_item_ids")):
            violated.add("R4")
    return sorted(violated)


def _refund_allowed(db: dict, order: dict, payment_method_id) -> bool:
    history = order.get("payment_history") or []
    original = history[0].get("payment_method_id") if history else None
    if original is not None and payment_method_id == original:
        return True
    user = db.get("users", {}).get(order.get("user_id"), {})
    return (isinstance(payment_method_id, str) and payment_method_id.startswith("gift_card_")
            and payment_method_id in user.get("payment_methods", {}))


def _exchange_allowed(db: dict, order: dict, item_ids, new_item_ids) -> bool:
    if not isinstance(item_ids, list) or not isinstance(new_item_ids, list):
        return False
    if not item_ids or len(item_ids) != len(new_item_ids):
        return False
    by_id = {it["item_id"]: it for it in order.get("items", [])}
    for old, new in zip(item_ids, new_item_ids):
        if old not in by_id or new == old:
            return False
        product = db.get("products", {}).get(by_id[old]["product_id"])
        variant = (product or {}).get("variants", {}).get(new)
        if variant is None or not variant.get("available"):
            return False
    return True
