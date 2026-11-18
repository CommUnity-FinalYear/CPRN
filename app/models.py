from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import (
    String, Integer, ForeignKey, Text, DateTime, Float, Table, Column, Computed, Index, UniqueConstraint, JSON,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.sql import func
from .database import Base
from datetime import datetime
from typing import List, Optional


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    poster_type: Mapped[str] = mapped_column(String(50)) # 'individual' or 'organization'
    org_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    avatar_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    auth_provider: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, default="local")
    google_provider_id: Mapped[Optional[str]] = mapped_column(String(255), unique=True, nullable=True, index=True)
    is_email_verified: Mapped[bool] = mapped_column(default=False)

    # community | student | expert | admin  (see app/core/roles.py). Never writable through user-facing schemas.
    role: Mapped[str] = mapped_column(String(20), default="community", server_default="community", index=True)
    # Coarse activity timestamp (updated at most every few minutes) used for aggregate pilot analytics only.
    last_active_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    problems: Mapped[List["Problem"]] = relationship(back_populates="author")

    following: Mapped[List["User"]] = relationship(
        "User",
        secondary="follows",
        primaryjoin="User.id==follows.c.follower_id",
        secondaryjoin="User.id==follows.c.followed_id",
        back_populates="followers"
    )
    followers: Mapped[List["User"]] = relationship(
        "User",
        secondary="follows",
        primaryjoin="User.id==follows.c.followed_id",
        secondaryjoin="User.id==follows.c.follower_id",
        back_populates="following"
    )
    comments: Mapped[List["Comment"]] = relationship(back_populates="author")

follows_table = Table(
    "follows",
    Base.metadata,
    Column("follower_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("followed_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
)

class Problem(Base):
    __tablename__ = "problems"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(String(100), index=True)
    project_type: Mapped[str] = mapped_column(String(50)) # 'paid' or 'open_source'
    timeline: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    image_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    document_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # approved | pending | rejected | changes_requested  – set only by the moderation service / administrators.
    moderation_status: Mapped[str] = mapped_column(String(20), default="approved", server_default="approved", index=True)

    # Weighted full-text vector (title A, category B, description C, details D) used by relevance-ranked search.
    search_vector: Mapped[Optional[str]] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('english', coalesce(title, '')), 'A') || "
            "setweight(to_tsvector('english', coalesce(category, '')), 'B') || "
            "setweight(to_tsvector('english', coalesce(description, '')), 'C') || "
            "setweight(to_tsvector('english', coalesce(details, '')), 'D')",
            persisted=True,
        ),
        deferred=True,
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (Index("ix_problems_search_vector", "search_vector", postgresql_using="gin"),)

    author: Mapped["User"] = relationship(back_populates="problems")
    stats: Mapped["ProblemStats"] = relationship(back_populates="problem", uselist=False, cascade="all, delete-orphan")
    threads: Mapped[List["MessageThread"]] = relationship(back_populates="problem", cascade="all, delete-orphan")


class ProblemStats(Base):
    __tablename__ = "problem_stats"

    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id"), primary_key=True)
    likes: Mapped[int] = mapped_column(Integer, default=0)
    comments: Mapped[int] = mapped_column(Integer, default=0)
    views: Mapped[int] = mapped_column(Integer, default=0)

    problem: Mapped["Problem"] = relationship(back_populates="stats")

class MessageThread(Base):
    __tablename__ = "message_threads"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id"))
    applicant_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    problem: Mapped["Problem"] = relationship(back_populates="threads")
    applicant: Mapped["User"] = relationship(foreign_keys=[applicant_id])
    author: Mapped["User"] = relationship(foreign_keys=[author_id])
    messages: Mapped[List["Message"]] = relationship(back_populates="thread", cascade="all, delete-orphan")

class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    thread_id: Mapped[int] = mapped_column(ForeignKey("message_threads.id"))
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    content: Mapped[str] = mapped_column(Text)
    document_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    budget: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    thread: Mapped["MessageThread"] = relationship(back_populates="messages")
    sender: Mapped["User"] = relationship(foreign_keys=[sender_id])

class Comment(Base):
    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    content: Mapped[str] = mapped_column(Text)
    moderation_status: Mapped[str] = mapped_column(String(20), default="approved", server_default="approved")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    problem: Mapped["Problem"] = relationship()
    author: Mapped["User"] = relationship(back_populates="comments")

class DirectConversation(Base):
    """A 1-to-1 chat between two users (user_a_id < user_b_id for uniqueness)."""
    __tablename__ = "direct_conversations"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_a_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    user_b_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    last_message_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    user_a: Mapped["User"] = relationship(foreign_keys=[user_a_id])
    user_b: Mapped["User"] = relationship(foreign_keys=[user_b_id])
    direct_messages: Mapped[List["DirectMessage"]] = relationship(back_populates="conversation", cascade="all, delete-orphan", order_by="DirectMessage.created_at")

class DirectMessage(Base):
    __tablename__ = "direct_messages"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("direct_conversations.id", ondelete="CASCADE"))
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    content: Mapped[str] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    conversation: Mapped["DirectConversation"] = relationship(back_populates="direct_messages")
    sender: Mapped["User"] = relationship(foreign_keys=[sender_id])


# ───────────────────────────── per-user likes ─────────────────────────────
class PostLike(Base):
    """One row per (user, problem) – a user can like a problem at most once."""
    __tablename__ = "post_likes"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ───────────────────────── teams & structured proposals ─────────────────────────
class Team(Base):
    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    leader_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    leader: Mapped["User"] = relationship(foreign_keys=[leader_id])
    members: Mapped[List["TeamMember"]] = relationship(back_populates="team", cascade="all, delete-orphan")


class TeamMember(Base):
    __tablename__ = "team_members"

    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    team: Mapped["Team"] = relationship(back_populates="members")
    user: Mapped["User"] = relationship()


class Proposal(Base):
    """A team's structured solution proposal for a problem.

    status:            submitted | changes_requested | approved | rejected | withdrawn   (expert workflow)
    moderation_status: approved | pending | rejected | changes_requested                 (abuse detection)
    """
    __tablename__ = "proposals"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"), index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), index=True)
    submitted_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))

    title: Mapped[str] = mapped_column(String(255))
    summary: Mapped[str] = mapped_column(Text)
    approach: Mapped[str] = mapped_column(Text)
    timeline: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    budget: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    document_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    status: Mapped[str] = mapped_column(String(24), default="submitted", server_default="submitted", index=True)
    moderation_status: Mapped[str] = mapped_column(String(20), default="approved", server_default="approved")
    revision: Mapped[int] = mapped_column(Integer, default=1, server_default="1")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (UniqueConstraint("problem_id", "team_id", name="uq_proposal_problem_team"),)

    problem: Mapped["Problem"] = relationship()
    team: Mapped["Team"] = relationship()
    submitter: Mapped["User"] = relationship(foreign_keys=[submitted_by])
    reviews: Mapped[List["ProposalReview"]] = relationship(
        back_populates="proposal", cascade="all, delete-orphan", order_by="ProposalReview.id"
    )


class ProposalReview(Base):
    """Append-only review history. Each row is one expert decision on one revision of a proposal."""
    __tablename__ = "proposal_reviews"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    proposal_id: Mapped[int] = mapped_column(ForeignKey("proposals.id", ondelete="CASCADE"), index=True)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    proposal_revision: Mapped[int] = mapped_column(Integer)
    decision: Mapped[str] = mapped_column(String(20))  # approve | reject | request_changes

    # 1-5 rubric scores (paper §3.5: feasibility, technical quality, expected impact, implementation strategy)
    feasibility: Mapped[int] = mapped_column(Integer)
    technical_quality: Mapped[int] = mapped_column(Integer)
    impact: Mapped[int] = mapped_column(Integer)
    implementation: Mapped[int] = mapped_column(Integer)
    overall_score: Mapped[float] = mapped_column(Float)  # weighted mean of the four scores, on the 1-5 scale
    feedback: Mapped[str] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("proposal_id", "reviewer_id", "proposal_revision", name="uq_review_once_per_revision"),
    )

    proposal: Mapped["Proposal"] = relationship(back_populates="reviews")
    reviewer: Mapped["User"] = relationship(foreign_keys=[reviewer_id])


# ───────────────────────── automated abuse detection ─────────────────────────
class ModerationRecord(Base):
    """Latest automated-check / administrator-review state of one piece of user content."""
    __tablename__ = "moderation_records"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    content_type: Mapped[str] = mapped_column(String(20))  # problem | proposal | comment
    content_id: Mapped[int] = mapped_column(Integer)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))

    # auto_approved | flagged | approved | rejected | changes_requested
    status: Mapped[str] = mapped_column(String(20), index=True)
    risk_score: Mapped[float] = mapped_column(Float)
    reasons: Mapped[list] = mapped_column(JSON, default=list)  # [{"rule": ..., "weight": ..., "detail": ...}]
    content_snapshot: Mapped[str] = mapped_column(Text, default="")

    reviewed_by: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    admin_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    __table_args__ = (UniqueConstraint("content_type", "content_id", name="uq_moderation_content"),)

    events: Mapped[List["ModerationEvent"]] = relationship(
        back_populates="record", cascade="all, delete-orphan", order_by="ModerationEvent.id"
    )
    author: Mapped["User"] = relationship(foreign_keys=[author_id])


class ModerationEvent(Base):
    """Append-only audit log of every automated and administrator moderation decision."""
    __tablename__ = "moderation_events"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    record_id: Mapped[int] = mapped_column(ForeignKey("moderation_records.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)  # NULL = system
    action: Mapped[str] = mapped_column(String(30))  # auto_check | approve | reject | request_changes | resubmitted
    from_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str] = mapped_column(String(20))
    risk_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    record: Mapped["ModerationRecord"] = relationship(back_populates="events")


# ───────────────────────── pilot feedback ─────────────────────────
class Feedback(Base):
    """One System Usability Scale (SUS) questionnaire response per user per round."""
    __tablename__ = "feedback"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    round: Mapped[str] = mapped_column(String(40), default="pilot-1", server_default="pilot-1")
    role: Mapped[str] = mapped_column(String(20))
    sus_answers: Mapped[list] = mapped_column(JSON)       # ten integers 1-5, standard SUS item order
    sus_score: Mapped[float] = mapped_column(Float)       # 0-100
    would_use_again: Mapped[int] = mapped_column(Integer)  # 1-5
    comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (UniqueConstraint("user_id", "round", name="uq_feedback_user_round"),)
