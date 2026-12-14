"""F3/F4 conversaciones outbox handoffs — implementado por Aladín."""
from alembic import op
import sqlalchemy as sa
revision = 'f3f400000001'
down_revision = 'e3db99e45774'
branch_labels = None
depends_on = None
def upgrade():
    op.create_table('conversation_states',
        sa.Column('tenant_id', sa.String(64), nullable=False),
        sa.Column('customer_phone', sa.String(32), nullable=False),
        sa.Column('step', sa.String(32), nullable=False),
        sa.Column('data', sa.Text(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id']),
        sa.PrimaryKeyConstraint('tenant_id', 'customer_phone'))
    op.create_table('message_logs',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('tenant_id', sa.String(64), nullable=False),
        sa.Column('customer_phone', sa.String(32), nullable=False),
        sa.Column('direction', sa.String(8), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('wamid', sa.String(128), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tenant_id', 'wamid'))
    op.create_index('ix_message_logs_tenant_id', 'message_logs', ['tenant_id'])
    op.create_index('ix_message_logs_customer_phone', 'message_logs', ['customer_phone'])
    op.create_table('outbox_messages',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('tenant_id', sa.String(64), nullable=False),
        sa.Column('recipient', sa.String(32), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('kind', sa.String(32), nullable=False),
        sa.Column('order_id', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['tenant_id', 'order_id'], ['orders.tenant_id', 'orders.id']),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id']),
        sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_outbox_messages_tenant_id', 'outbox_messages', ['tenant_id'])
    op.create_table('handoff_records',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('tenant_id', sa.String(64), nullable=False),
        sa.Column('customer_phone', sa.String(32), nullable=False),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column('status', sa.String(16), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['tenant_id'], ['tenants.id']),
        sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_handoff_records_tenant_id', 'handoff_records', ['tenant_id'])
def downgrade():
    op.drop_table('handoff_records')
    op.drop_table('outbox_messages')
    op.drop_table('message_logs')
    op.drop_table('conversation_states')
