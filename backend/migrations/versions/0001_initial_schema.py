"""Create initial Inkwell schema."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def json_type():
    return sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "preference_profiles",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("topics", json_type(), nullable=False),
        sa.Column("locations", json_type(), nullable=False),
        sa.Column("language", sa.String(length=2), nullable=False, server_default="en"),
        sa.Column("preferred_sources", json_type(), nullable=False),
        sa.Column("excluded_topics", json_type(), nullable=False),
        sa.Column("additional_interests", sa.Text(), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "articles",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("title", sa.String(length=1000), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("source", sa.String(length=200), nullable=False, server_default="Unknown source"),
        sa.Column("category", sa.String(length=120), nullable=False, server_default="News"),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("article_language", sa.String(length=12), nullable=False, server_default="und"),
        sa.Column("extraction_status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("summary_source", sa.String(length=32), nullable=False, server_default="unavailable"),
        sa.Column("keywords", json_type(), nullable=False),
        sa.Column("semantic_embedding", json_type(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("url", name="uq_articles_url"),
    )
    op.create_index("ix_articles_url", "articles", ["url"])
    op.create_table(
        "translation_cache",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("article_id", sa.Integer(), sa.ForeignKey("articles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_language", sa.String(length=2), nullable=False),
        sa.Column("field_name", sa.String(length=32), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("translated_text", sa.Text(), nullable=False),
        sa.Column("detected_source_language", sa.String(length=12), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("article_id", "target_language", "field_name", "content_hash", name="uq_article_translation_version"),
    )
    op.create_index("ix_translation_cache_article_id", "translation_cache", ["article_id"])
    op.create_table(
        "editions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("profile_id", sa.String(length=36), sa.ForeignKey("preference_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("language", sa.String(length=2), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("article_ids", json_type(), nullable=False),
        sa.Column("content_snapshot", json_type(), nullable=False),
        sa.Column("ranking_method", sa.String(length=64), nullable=False, server_default="tfidf"),
    )
    op.create_index("ix_editions_profile_id", "editions", ["profile_id"])
    op.create_table(
        "delivery_preferences",
        sa.Column("profile_id", sa.String(length=36), sa.ForeignKey("preference_profiles.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("email_enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("email", sa.String(length=320), nullable=False, server_default=""),
        sa.Column("delivery_time", sa.String(length=5), nullable=False, server_default="07:00"),
        sa.Column("frequency", sa.String(length=20), nullable=False, server_default="daily"),
    )


def downgrade() -> None:
    op.drop_table("delivery_preferences")
    op.drop_index("ix_editions_profile_id", table_name="editions")
    op.drop_table("editions")
    op.drop_index("ix_translation_cache_article_id", table_name="translation_cache")
    op.drop_table("translation_cache")
    op.drop_index("ix_articles_url", table_name="articles")
    op.drop_table("articles")
    op.drop_table("preference_profiles")