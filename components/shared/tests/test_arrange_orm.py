"""The worker writes the Arrange tables (prep, proposals, renders, assistant
messages); this mirror must match the EF AddArrange migration column for column."""
from __future__ import annotations

from sqlalchemy import create_engine, inspect
from sqlalchemy.dialects import postgresql

from aimusic_shared.models import Base
from aimusic_shared.models_arrange import (
    ArrangeMessage,
    ArrangePrep,
    ArrangeProposal,
    ArrangeRender,
    Arrangement,
)

EXPECTED = {
    "arrange_preps": {"id", "song_version_id", "status", "error", "prep_version", "song_map",
                      "user_edits", "created_at", "updated_at"},
    "arrangements": {"id", "song_version_id", "user_id", "kept_proposal_id", "created_at",
                     "updated_at"},
    "arrange_proposals": {"id", "arrangement_id", "ordinal", "parent_id", "source", "request",
                          "summary", "order", "cut_list", "reasons", "findings", "stats",
                          "daw_plan", "daw_ticks", "target_seconds", "prompt_version", "model",
                          "llm_call_id", "status", "error", "created_at"},
    "arrange_renders": {"id", "proposal_id", "storage_key", "render_version", "join_scores",
                        "seconds", "status", "error", "created_at"},
    "arrange_messages": {"id", "arrangement_id", "role", "status", "mode", "content", "question",
                         "answer_to", "proposal_id", "llm_call_id", "error", "created_at",
                         "completed_at"},
}


def test_tables_and_columns_match_the_prp_schema():
    for model in (ArrangePrep, Arrangement, ArrangeProposal, ArrangeRender, ArrangeMessage):
        assert set(model.__table__.columns.keys()) == EXPECTED[model.__tablename__]


def test_version_scoped_uniques_and_cascades():
    for model in (ArrangePrep, Arrangement):
        fk = next(iter(model.__table__.c.song_version_id.foreign_keys))
        assert fk.column.table.name == "song_versions" and fk.ondelete == "CASCADE"
        uniques = [c for c in model.__table__.constraints if c.__class__.__name__ == "UniqueConstraint"]
        assert [list(c.columns.keys()) for c in uniques] == [["song_version_id"]]
    fk = next(iter(ArrangeRender.__table__.c.proposal_id.foreign_keys))
    assert fk.column.table.name == "arrange_proposals" and fk.ondelete == "CASCADE"
    uniques = [c for c in ArrangeProposal.__table__.constraints
               if c.__class__.__name__ == "UniqueConstraint"]
    assert [list(c.columns.keys()) for c in uniques] == [["arrangement_id", "ordinal"]]


def test_daw_ticks_is_an_int_array_on_postgres():
    col = ArrangeProposal.__table__.c.daw_ticks
    assert col.type.compile(dialect=postgresql.dialect()) == "INTEGER[]"


def test_llm_call_id_is_a_ulid_string_like_coach_messages():
    # llm_calls.id is String(40) (ULID) — a uuid column would reject every write.
    for model in (ArrangeProposal, ArrangeMessage):
        assert model.__table__.c.llm_call_id.type.compile(dialect=postgresql.dialect()) == "VARCHAR(40)"


def test_tables_build_on_sqlite_for_worker_unit_tests():
    from sqlalchemy.ext.compiler import compiles

    @compiles(postgresql.JSONB, "sqlite")
    def _jsonb(_element, _compiler, **_kw):  # same shim as the worker conftest
        return "JSON"

    engine = create_engine("sqlite:///:memory:")
    tables = [m.__table__ for m in (ArrangePrep, Arrangement, ArrangeProposal, ArrangeRender,
                                    ArrangeMessage)]
    Base.metadata.create_all(engine, tables=[Base.metadata.tables["users"],
                                             Base.metadata.tables["songs"],
                                             Base.metadata.tables["song_versions"], *tables])
    assert set(EXPECTED) <= set(inspect(engine).get_table_names())
