"""Initial migration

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


def _ts():
    return sa.DateTime(timezone=True)


def upgrade() -> None:
    """Create the pre-Alembic baseline schema (if missing) and drop the obsolete `items` table.

    HISTORY / WHY THIS EXISTS
    The application's tables were originally created outside Alembic (SQLAlchemy ``create_all``), and the
    migrations that followed (0d44e9b2637b, 6367fef3ca40, 3f7a5e714f8e, 776c7c4a1814) are deltas that assume
    those tables already exist. On an empty database ``alembic upgrade head`` therefore failed at
    0d44e9b2637b. This revision now creates the tables in the exact shape those later revisions expect.

    Every table is guarded with ``has_table`` so databases that already contain the tables are unaffected
    (and databases already stamped at a later revision never run this function at all).
    """
    bind = op.get_bind()
    insp = sa.inspect(bind)

    def missing(name: str) -> bool:
        return not insp.has_table(name)

    if missing("users"):
        op.create_table(
            "users",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(length=255), nullable=False),
            sa.Column("email", sa.String(length=255), nullable=False),
            sa.Column("password_hash", sa.String(length=255), nullable=True),
            sa.Column("poster_type", sa.String(length=50), nullable=False),
            sa.Column("org_name", sa.String(length=255), nullable=True),
            sa.Column("avatar_url", sa.String(length=255), nullable=True),
            sa.Column("auth_provider", sa.String(length=50), nullable=True),
            sa.Column("google_provider_id", sa.String(length=255), nullable=True),
            # removed again by 6367fef3ca40
            sa.Column("github_provider_id", sa.String(length=255), nullable=True),
            sa.Column("created_at", _ts(), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", _ts(), server_default=sa.text("now()"), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_users_id"), "users", ["id"], unique=False)
        op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)
        op.create_index(op.f("ix_users_google_provider_id"), "users", ["google_provider_id"], unique=True)
        op.create_index(op.f("ix_users_github_provider_id"), "users", ["github_provider_id"], unique=True)

    if missing("problems"):
        op.create_table(
            "problems",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("details", sa.Text(), nullable=True),
            sa.Column("category", sa.String(length=100), nullable=False),
            sa.Column("project_type", sa.String(length=50), nullable=False),
            sa.Column("timeline", sa.String(length=100), nullable=True),
            sa.Column("image_url", sa.String(length=255), nullable=True),
            # document_url is added later by 3f7a5e714f8e
            sa.Column("created_at", _ts(), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", _ts(), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_problems_id"), "problems", ["id"], unique=False)

    if missing("problem_stats"):
        op.create_table(
            "problem_stats",
            sa.Column("problem_id", sa.Integer(), nullable=False),
            sa.Column("likes", sa.Integer(), nullable=False),
            sa.Column("comments", sa.Integer(), nullable=False),
            sa.Column("views", sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(["problem_id"], ["problems.id"]),
            sa.PrimaryKeyConstraint("problem_id"),
        )

    if missing("message_threads"):
        op.create_table(
            "message_threads",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("problem_id", sa.Integer(), nullable=False),
            sa.Column("applicant_id", sa.Integer(), nullable=False),
            sa.Column("author_id", sa.Integer(), nullable=False),
            sa.Column("created_at", _ts(), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", _ts(), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["applicant_id"], ["users.id"]),
            sa.ForeignKeyConstraint(["author_id"], ["users.id"]),
            sa.ForeignKeyConstraint(["problem_id"], ["problems.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_message_threads_id"), "message_threads", ["id"], unique=False)

    if missing("messages"):
        op.create_table(
            "messages",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("thread_id", sa.Integer(), nullable=False),
            sa.Column("sender_id", sa.Integer(), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("document_url", sa.String(length=255), nullable=True),
            sa.Column("budget", sa.Float(), nullable=True),
            sa.Column("created_at", _ts(), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["sender_id"], ["users.id"]),
            sa.ForeignKeyConstraint(["thread_id"], ["message_threads.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_messages_id"), "messages", ["id"], unique=False)

    if missing("comments"):
        # nullable timestamps + no id index: 776c7c4a1814 tightens these afterwards
        op.create_table(
            "comments",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("problem_id", sa.Integer(), nullable=False),
            sa.Column("author_id", sa.Integer(), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("created_at", _ts(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=True),
            sa.Column("updated_at", _ts(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=True),
            sa.ForeignKeyConstraint(["author_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["problem_id"], ["problems.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )

    if missing("follows"):
        op.create_table(
            "follows",
            sa.Column("follower_id", sa.Integer(), nullable=False),
            sa.Column("followed_id", sa.Integer(), nullable=False),
            sa.ForeignKeyConstraint(["followed_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["follower_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("follower_id", "followed_id"),
        )

    if missing("direct_conversations"):
        op.create_table(
            "direct_conversations",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("user_a_id", sa.Integer(), nullable=False),
            sa.Column("user_b_id", sa.Integer(), nullable=False),
            sa.Column("last_message_at", _ts(), nullable=True),
            sa.Column("created_at", _ts(), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["user_a_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_b_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_direct_conversations_id"), "direct_conversations", ["id"], unique=False)

    if missing("direct_messages"):
        op.create_table(
            "direct_messages",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("conversation_id", sa.Integer(), nullable=False),
            sa.Column("sender_id", sa.Integer(), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("is_read", sa.Boolean(), nullable=False),
            sa.Column("created_at", _ts(), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["conversation_id"], ["direct_conversations.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["sender_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(op.f("ix_direct_messages_id"), "direct_messages", ["id"], unique=False)

    # The original autogenerated body: drop the obsolete `items` table (only present on very old databases).
    if insp.has_table("items"):
        op.drop_index(op.f("ix_items_description"), table_name="items")
        op.drop_index(op.f("ix_items_id"), table_name="items")
        op.drop_index(op.f("ix_items_title"), table_name="items")
        op.drop_table("items")


def downgrade() -> None:
    """Downgrade schema."""
    # ### commands auto generated by Alembic - please adjust! ###
    op.create_table('items',
    sa.Column('id', sa.INTEGER(), autoincrement=True, nullable=False),
    sa.Column('title', sa.VARCHAR(), autoincrement=False, nullable=False),
    sa.Column('description', sa.VARCHAR(), autoincrement=False, nullable=True),
    sa.Column('is_active', sa.BOOLEAN(), autoincrement=False, nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('items_pkey'))
    )
    op.create_index(op.f('ix_items_title'), 'items', ['title'], unique=False)
    op.create_index(op.f('ix_items_id'), 'items', ['id'], unique=False)
    op.create_index(op.f('ix_items_description'), 'items', ['description'], unique=False)
    # ### end Alembic commands ###
