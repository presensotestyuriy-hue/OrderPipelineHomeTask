from __future__ import annotations

from unittest.mock import ANY

ITEM = {"name": "Pizza", "quantity": 2, "unit_price": "10.00"}


def _order(**overrides) -> dict:
    base = {
        "id": ANY,
        "client_order_id": ANY,
        "customer_name": ANY,
        "restaurant_id": ANY,
        "courier_id": None,
        "items": ANY,
        "total_amount": ANY,
        "status": ANY,
        "failure_reason": None,
        "created_at": ANY,
        "updated_at": ANY,
    }
    base.update(overrides)
    return base


async def test_create_order_returns_a_placed_order(client):
    resp = await client.post("/api/orders", json={"customer_name": "Alice", "items": [ITEM]})

    assert (resp.status_code, resp.json()) == (
        201,
        {
            "success": True,
            "error": None,
            "data": _order(customer_name="Alice", items=[ITEM], total_amount="20.00", status="placed"),
        },
    )


async def test_create_order_is_idempotent_on_client_order_id(client):
    payload = {"client_order_id": "order-abc", "customer_name": "Bob", "items": [ITEM]}

    first = await client.post("/api/orders", json=payload)
    second = await client.post("/api/orders", json=payload)

    assert (first.status_code, first.json()) == (
        201,
        {
            "success": True,
            "error": None,
            "data": _order(client_order_id="order-abc", customer_name="Bob", items=[ITEM], total_amount="20.00", status="placed"),
        },
    )
    assert (second.status_code, second.json()) == (200, first.json())


async def test_create_order_rejects_empty_items(client):
    resp = await client.post("/api/orders", json={"customer_name": "Carol", "items": []})

    assert (resp.status_code, resp.json()) == (
        400,
        {"success": False, "data": None, "error": {"code": "invalid_request", "msg": ANY}},
    )


async def test_get_order_returns_404_for_a_missing_order(client):
    missing_id = "11111111-1111-1111-1111-111111111111"

    resp = await client.get(f"/api/orders/{missing_id}")

    assert (resp.status_code, resp.json()) == (
        404,
        {
            "success": False,
            "data": None,
            "error": {"code": "order_not_found", "msg": f"Order {missing_id} does not exist"},
        },
    )


async def test_get_order_rejects_a_non_uuid_id(client):
    resp = await client.get("/api/orders/not-a-uuid")

    assert (resp.status_code, resp.json()) == (
        400,
        {"success": False, "data": None, "error": {"code": "invalid_request", "msg": "Order id must be a UUID"}},
    )


async def test_get_order_round_trips_what_was_created(client):
    created = await client.post("/api/orders", json={"customer_name": "Dana", "items": [ITEM]})

    resp = await client.get(f"/api/orders/{created.json()['data']['id']}")

    assert (resp.status_code, resp.json()) == (200, {"success": True, "error": None, "data": created.json()["data"]})


async def test_cancel_order_from_placed_succeeds(client):
    created = await client.post("/api/orders", json={"customer_name": "Eve", "items": [ITEM]})
    order_id = created.json()["data"]["id"]

    resp = await client.post(f"/api/orders/{order_id}/cancel")

    assert (resp.status_code, resp.json()) == (
        200,
        {"success": True, "error": None, "data": {**created.json()["data"], "status": "cancelled", "updated_at": ANY}},
    )


async def test_cancelling_an_already_cancelled_order_returns_409(client):
    created = await client.post("/api/orders", json={"customer_name": "Frank", "items": [ITEM]})
    order_id = created.json()["data"]["id"]
    await client.post(f"/api/orders/{order_id}/cancel")

    resp = await client.post(f"/api/orders/{order_id}/cancel")

    assert (resp.status_code, resp.json()) == (
        409,
        {
            "success": False,
            "data": None,
            "error": {"code": "order_not_cancellable", "msg": f"Order {order_id} is 'cancelled', cannot be cancelled"},
        },
    )


async def test_list_orders_filters_by_status(client):
    created = await client.post("/api/orders", json={"customer_name": "Grace", "items": [ITEM]})

    resp = await client.get("/api/orders", params={"status": "placed"})

    assert (resp.status_code, resp.json()["success"]) == (200, True)
    assert created.json()["data"] in resp.json()["data"]
    assert all(order["status"] == "placed" for order in resp.json()["data"])


async def test_list_orders_rejects_an_unknown_status(client):
    resp = await client.get("/api/orders", params={"status": "bogus"})

    assert (resp.status_code, resp.json()) == (
        400,
        {"success": False, "data": None, "error": {"code": "invalid_request", "msg": "Unknown status 'bogus'"}},
    )


async def test_health_reports_ok(client):
    resp = await client.get("/health")

    assert (resp.status_code, resp.json()) == (200, {"status": "ok", "database": True})


async def test_advance_on_a_terminal_order_returns_409(client):
    created = await client.post("/api/orders", json={"customer_name": "Heidi", "items": [ITEM]})
    order_id = created.json()["data"]["id"]
    await client.post(f"/api/orders/{order_id}/cancel")

    resp = await client.post(f"/api/orders/{order_id}/advance")

    assert (resp.status_code, resp.json()) == (
        409,
        {
            "success": False,
            "data": None,
            "error": {"code": "order_not_advanceable", "msg": f"Order {order_id} is 'cancelled', nothing left to advance"},
        },
    )


async def test_advance_on_an_in_flight_order_is_accepted_immediately(client):
    created = await client.post("/api/orders", json={"customer_name": "Ivan", "items": [ITEM]})

    resp = await client.post(f"/api/orders/{created.json()['data']['id']}/advance")

    # 202: dispatches the downstream call in the background, so the body here is still "placed"
    assert (resp.status_code, resp.json()) == (202, {"success": True, "error": None, "data": created.json()["data"]})


async def test_decline_cancels_an_in_flight_order_immediately(client):
    created = await client.post("/api/orders", json={"customer_name": "Judy", "items": [ITEM]})
    order_id = created.json()["data"]["id"]

    resp = await client.post(f"/api/orders/{order_id}/decline")

    # cancelled, not failed - failed is reserved for the pipeline exhausting retries on its own
    assert (resp.status_code, resp.json()) == (
        200,
        {"success": True, "error": None, "data": {**created.json()["data"], "status": "cancelled", "updated_at": ANY}},
    )


async def test_decline_on_an_already_terminal_order_returns_409(client):
    created = await client.post("/api/orders", json={"customer_name": "Karl", "items": [ITEM]})
    order_id = created.json()["data"]["id"]
    await client.post(f"/api/orders/{order_id}/decline")

    resp = await client.post(f"/api/orders/{order_id}/decline")

    assert (resp.status_code, resp.json()) == (
        409,
        {"success": False, "data": None, "error": {"code": "order_not_advanceable", "msg": f"Order {order_id} is already 'cancelled'"}},
    )


async def test_board_groups_orders_by_status(client):
    created = await client.post("/api/orders", json={"customer_name": "Liam", "items": [ITEM]})
    declined = await client.post("/api/orders", json={"customer_name": "Mona", "items": [ITEM]})
    declined_id = declined.json()["data"]["id"]
    await client.post(f"/api/orders/{declined_id}/decline")

    resp = await client.get("/api/orders/board")

    assert resp.status_code == 200
    board = resp.json()["data"]
    assert created.json()["data"] in board["placed"]
    assert declined_id in [o["id"] for o in board["cancelled"]]
    assert declined_id not in [o["id"] for o in board["placed"]]


async def test_place_demo_order_creates_a_random_order(client):
    resp = await client.post("/api/orders/demo")

    assert (resp.status_code, resp.json()) == (
        201,
        {"success": True, "error": None, "data": _order(items=ANY, total_amount=ANY, status="placed")},
    )
