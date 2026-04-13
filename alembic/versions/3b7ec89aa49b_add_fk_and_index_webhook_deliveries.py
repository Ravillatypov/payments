"""add_fk_and_index_webhook_deliveries

Revision ID: 3b7ec89aa49b
Revises: f6986a2d640c
Create Date: 2026-04-13 01:11:13.384929

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3b7ec89aa49b'
down_revision: Union[str, Sequence[str], None] = 'f6986a2d640c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # FK: webhook_deliveries.event_id → payments.id
    op.create_foreign_key(
        'fk_webhook_deliveries_event_id_payments',
        'webhook_deliveries',
        'payments',
        ['event_id'],
        ['id'],
        ondelete='CASCADE',
    )
    # Partial index for pending webhook deliveries query (success = false)
    op.create_index(
        'ix_webhook_deliveries_pending',
        'webhook_deliveries',
        ['attempt_number', 'delivered_at'],
        postgresql_where=sa.text('success = false'),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_webhook_deliveries_pending', table_name='webhook_deliveries')
    op.drop_constraint(
        'fk_webhook_deliveries_event_id_payments',
        'webhook_deliveries',
        type_='foreignkey',
    )
