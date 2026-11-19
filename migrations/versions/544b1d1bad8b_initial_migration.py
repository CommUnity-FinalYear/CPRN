"""Initial migration - create all core tables

Revision ID: 544b1d1bad8b
Revises: 
Create Date: 2026-08-11 09:13:10.582968

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '544b1d1bad8b'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create all core tables if they don't already exist."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = inspector.get_table_names()

    # --- users ---
    if 'users' not in existing:
        op.create_table(
            'users',
            sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column('name', sa.String(255), nullable=False),
            sa.Column('email', sa.String(255), nullable=False, unique=True),
            sa.Column('password_hash', sa.String(255), nullable=True),
            sa.Column('poster_type', sa.String(50), nullable=False),
            sa.Column('org_name', sa.String(255), nullable=True),
            sa.Column('avatar_url', sa.String(255), nullable=True),
            sa.Column('bio', sa.Text(), nullable=True),
            sa.Column('auth_provider', sa.String(50), nullable=True, server_default='local'),
            sa.Column('google_provider_id', sa.String(255), nullable=True, unique=True),
            sa.Column('github_provider_id', sa.String(255), nullable=True, unique=True),
            sa.Column('is_email_verified', sa.Boolean(), nullable=False, server_default='false'),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index('ix_users_id', 'users', ['id'], unique=False)
        op.create_index('ix_users_email', 'users', ['email'], unique=True)
        op.create_index('ix_users_google_provider_id', 'users', ['google_provider_id'], unique=True)

    # --- follows ---
    if 'follows' not in existing:
        op.create_table(
            'follows',
            sa.Column('follower_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
            sa.Column('followed_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
        )

    # --- problems ---
    if 'problems' not in existing:
        op.create_table(
            'problems',
            sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
            sa.Column('title', sa.String(255), nullable=False),
            sa.Column('description', sa.Text(), nullable=False),
            sa.Column('details', sa.Text(), nullable=True),
            sa.Column('category', sa.String(100), nullable=False),
            sa.Column('project_type', sa.String(50), nullable=False),
            sa.Column('timeline', sa.String(100), nullable=True),
            sa.Column('image_url', sa.String(255), nullable=True),
            sa.Column('document_url', sa.String(500), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index('ix_problems_id', 'problems', ['id'], unique=False)

    # --- problem_stats ---
    if 'problem_stats' not in existing:
        op.create_table(
            'problem_stats',
            sa.Column('problem_id', sa.Integer(), sa.ForeignKey('problems.id'), primary_key=True),
            sa.Column('likes', sa.Integer(), nullable=False, server_default='0'),
            sa.Column('comments', sa.Integer(), nullable=False, server_default='0'),
            sa.Column('views', sa.Integer(), nullable=False, server_default='0'),
        )

    # --- message_threads ---
    if 'message_threads' not in existing:
        op.create_table(
            'message_threads',
            sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column('problem_id', sa.Integer(), sa.ForeignKey('problems.id'), nullable=False),
            sa.Column('applicant_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
            sa.Column('author_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index('ix_message_threads_id', 'message_threads', ['id'], unique=False)

    # --- messages ---
    if 'messages' not in existing:
        op.create_table(
            'messages',
            sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column('thread_id', sa.Integer(), sa.ForeignKey('message_threads.id'), nullable=False),
            sa.Column('sender_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False),
            sa.Column('content', sa.Text(), nullable=False),
            sa.Column('document_url', sa.String(255), nullable=True),
            sa.Column('budget', sa.Float(), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index('ix_messages_id', 'messages', ['id'], unique=False)

    # --- comments ---
    if 'comments' not in existing:
        op.create_table(
            'comments',
            sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column('problem_id', sa.Integer(), sa.ForeignKey('problems.id', ondelete='CASCADE'), nullable=False),
            sa.Column('author_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
            sa.Column('content', sa.Text(), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index('ix_comments_id', 'comments', ['id'], unique=False)

    # --- direct_conversations ---
    if 'direct_conversations' not in existing:
        op.create_table(
            'direct_conversations',
            sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column('user_a_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
            sa.Column('user_b_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
            sa.Column('last_message_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index('ix_direct_conversations_id', 'direct_conversations', ['id'], unique=False)

    # --- direct_messages ---
    if 'direct_messages' not in existing:
        op.create_table(
            'direct_messages',
            sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column('conversation_id', sa.Integer(), sa.ForeignKey('direct_conversations.id', ondelete='CASCADE'), nullable=False),
            sa.Column('sender_id', sa.Integer(), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False),
            sa.Column('content', sa.Text(), nullable=False),
            sa.Column('is_read', sa.Boolean(), nullable=False, server_default='false'),
            sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index('ix_direct_messages_id', 'direct_messages', ['id'], unique=False)

    # Drop legacy items table if it somehow exists
    if 'items' in existing:
        op.drop_table('items')


def downgrade() -> None:
    """Drop all core tables."""
    op.drop_table('direct_messages')
    op.drop_table('direct_conversations')
    op.drop_table('comments')
    op.drop_table('messages')
    op.drop_table('message_threads')
    op.drop_table('problem_stats')
    op.drop_table('problems')
    op.drop_table('follows')
    op.drop_table('users')
