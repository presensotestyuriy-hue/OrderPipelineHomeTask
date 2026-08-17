"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-08-16

"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE orders (
            id              UUID           PRIMARY KEY DEFAULT gen_random_uuid(),
            client_order_id TEXT           NOT NULL UNIQUE,
            customer_name   TEXT           NOT NULL,
            restaurant_id   TEXT           NOT NULL,
            courier_id      TEXT,
            items           JSONB          NOT NULL,
            total_amount    NUMERIC(12, 2) NOT NULL CHECK (total_amount >= 0),
            status          TEXT           NOT NULL DEFAULT 'placed'
                                           CHECK (status IN (
                                               'placed', 'confirmed', 'preparing', 'ready',
                                               'out_for_delivery', 'delivered', 'cancelled', 'failed'
                                           )),
            failure_reason  TEXT,
            version         INTEGER        NOT NULL DEFAULT 0,
            created_at      TIMESTAMPTZ    NOT NULL DEFAULT NOW(),
            updated_at      TIMESTAMPTZ    NOT NULL DEFAULT NOW()
        )
        """
    )
    op.execute("CREATE INDEX ix_orders_status ON orders(status)")
    op.execute("CREATE INDEX ix_orders_created_at ON orders(created_at)")

    op.execute(
        """
        CREATE TABLE order_events (
            id          UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
            order_id    UUID        NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
            from_status TEXT,
            to_status   TEXT        NOT NULL,
            note        TEXT,
            created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    )
    op.execute("CREATE INDEX ix_order_events_order_id ON order_events(order_id)")


def downgrade() -> None:
    op.execute("DROP TABLE order_events")
    op.execute("DROP TABLE orders")
