from __future__ import annotations

from orderpipeline.common.models import Order


def serialize_order(order: Order) -> dict:
    return {
        "id": str(order.id),
        "client_order_id": order.client_order_id,
        "customer_name": order.customer_name,
        "restaurant_id": order.restaurant_id,
        "courier_id": order.courier_id,
        "items": order.items,
        "total_amount": str(order.total_amount),
        "status": order.status,
        "failure_reason": order.failure_reason,
        "created_at": order.created_at.isoformat(),
        "updated_at": order.updated_at.isoformat(),
    }
