"""F5 outbox worker claim/backoff — implementado por Aladín."""
from alembic import op
import sqlalchemy as sa
revision = 'f5f600000001'
down_revision = 'f3f400000001'
branch_labels = None
depends_on = None
def upgrade():
    op.add_column('outbox_messages', sa.Column('worker_id', sa.String(64), nullable=True))
    op.add_column('outbox_messages', sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True))
    op.add_column('outbox_messages', sa.Column('next_attempt_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('outbox_messages', sa.Column('provider_id', sa.String(128), nullable=True))
    op.add_column('outbox_messages', sa.Column('last_error', sa.String(64), nullable=True))
def downgrade():
    for col in ('last_error', 'provider_id', 'next_attempt_at', 'locked_until', 'worker_id'):
        op.drop_column('outbox_messages', col)
