"""Initialize current database structure

Revision ID: 0000001
Revises: 
Create Date: 2025-12-24 02:11:00.00000

"""
import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from alembic import op
from datetime import datetime
import uuid


# revision identifiers, used by Alembic.
revision = '000001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    # Create accounts table
    op.create_table(
        'accounts',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('plan', sa.String(length=50), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),  # active, suspended, deleted
        sa.Column('quota_daily', sa.Integer(), nullable=True, default=100),
        sa.Column('quota_monthly', sa.Integer(), nullable=True, default=30000),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('email')
    )
    
    # Create indexes for accounts table
    op.create_index(op.f('ix_accounts_email'), 'accounts', ['email'], unique=True)
    op.create_index(op.f('ix_accounts_plan'), 'accounts', ['plan'])
    op.create_index(op.f('ix_accounts_status'), 'accounts', ['status'])
    
    # Create api_keys table
    op.create_table(
        'api_keys',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('account_id', sa.String(length=32), nullable=False),
        sa.Column('key_hash', sa.String(length=255), nullable=False),
        sa.Column('key_prefix', sa.String(length=20), nullable=False),  # sk_live_xxx
        sa.Column('name', sa.String(length=255), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False),  # active, revoked
        sa.Column('last_used_at', sa.DateTime(), nullable=True),
        sa.Column('expires_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('key_hash'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE')
    )
    
    # Create indexes for api_keys table
    op.create_index(op.f('ix_api_keys_account_id'), 'api_keys', ['account_id'])
    op.create_index(op.f('ix_api_keys_status'), 'api_keys', ['status'])
    op.create_index(op.f('ix_api_keys_key_prefix'), 'api_keys', ['key_prefix'])
    
    # Create tasks table
    op.create_table(
        'tasks',
        sa.Column('id', sa.String(length=32), nullable=False),
        sa.Column('account_id', sa.String(length=32), nullable=False),
        sa.Column('task_id', sa.String(length=128), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),  # pending, processing, completed, failed
        sa.Column('progress', sa.Integer(), nullable=True, default=0),
        sa.Column('resume_id', sa.String(length=128), nullable=True),
        sa.Column('result_url', sa.String(length=512), nullable=True),
        sa.Column('error_message', sa.String(length=2048), nullable=True),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('task_id'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE')
    )
    
    # Create indexes for tasks table
    op.create_index(op.f('ix_tasks_account_id'), 'tasks', ['account_id'])
    op.create_index(op.f('ix_tasks_status'), 'tasks', ['status'])
    op.create_index(op.f('ix_tasks_task_id'), 'tasks', ['task_id'])


def downgrade():
    # Drop tasks table
    op.drop_index(op.f('ix_tasks_task_id'), table_name='tasks')
    op.drop_index(op.f('ix_tasks_status'), table_name='tasks')
    op.drop_index(op.f('ix_tasks_account_id'), table_name='tasks')
    op.drop_table('tasks')
    
    # Drop api_keys table
    op.drop_index(op.f('ix_api_keys_key_prefix'), table_name='api_keys')
    op.drop_index(op.f('ix_api_keys_status'), table_name='api_keys')
    op.drop_index(op.f('ix_api_keys_account_id'), table_name='api_keys')
    op.drop_table('api_keys')
    
    # Drop accounts table
    op.drop_index(op.f('ix_accounts_status'), table_name='accounts')
    op.drop_index(op.f('ix_accounts_plan'), table_name='accounts')
    op.drop_index(op.f('ix_accounts_email'), table_name='accounts')
    op.drop_table('accounts')