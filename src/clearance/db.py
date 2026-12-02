from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Engine,
    ForeignKey,
    Index,
    MetaData,
    Text,
    UniqueConstraint,
    create_engine,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from clearance.config import get_settings

ACCESS_LEVELS = ("engineering", "marketing", "people", "finance", "legal")
SOURCE_TYPES = ("handbook", "pdf")
CHUNK_STRATEGIES = ("fixed", "heading")
EMBEDDING_DIMENSIONS = 1536


def _in_list(column: str, values: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{value}'" for value in values)
    return f"{column} IN ({quoted})"


class Base(DeclarativeBase):
    # Stable constraint names keep autogenerate diffs and downgrades predictable.
    metadata = MetaData(
        naming_convention={
            "ix": "%(table_name)s_%(column_0_name)s_idx",
            "uq": "%(table_name)s_%(column_0_name)s_key",
            "ck": "%(table_name)s_%(constraint_name)s_check",
            "fk": "%(table_name)s_%(column_0_name)s_fkey",
            "pk": "%(table_name)s_pkey",
        }
    )


class Document(Base):
    # Access lives here, not on each chunk, so changing a page's access is a
    # one-row update with no re-embedding.
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(_in_list("source_type", SOURCE_TYPES), name="source_type"),
        CheckConstraint(_in_list("access_level", ACCESS_LEVELS), name="access_level"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source_type: Mapped[str] = mapped_column(Text)
    department: Mapped[str] = mapped_column(Text)
    access_level: Mapped[str] = mapped_column(Text, index=True)
    title: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(Text, unique=True)
    repo_path: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(Text)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    chunks: Mapped[list[Chunk]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "strategy", "chunk_index"),
        CheckConstraint(_in_list("strategy", CHUNK_STRATEGIES), name="strategy"),
        # One partial HNSW index per strategy so a query never walks the other's vectors.
        *(
            Index(
                f"chunks_{strategy}_embedding_idx",
                "embedding",
                postgresql_using="hnsw",
                postgresql_ops={"embedding": "vector_cosine_ops"},
                postgresql_where=f"strategy = '{strategy}'",
            )
            for strategy in CHUNK_STRATEGIES
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    strategy: Mapped[str] = mapped_column(Text)
    chunk_index: Mapped[int]
    heading_path: Mapped[str | None] = mapped_column(Text)
    page: Mapped[int | None]
    content: Mapped[str] = mapped_column(Text)
    token_count: Mapped[int]
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))

    document: Mapped[Document] = relationship(back_populates="chunks")


def make_engine(**engine_options: object) -> Engine:
    return create_engine(get_settings().database_url, **engine_options)
