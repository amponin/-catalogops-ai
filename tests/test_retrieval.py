"""Slice 5: FTS5 retrieval, metadata filters and citations."""

import pytest

from services.cases import list_case_views
from services.data_loader import load_demo_catalog
from services.ingestion import ingest_catalog
from services.retrieval import (
    add_knowledge_doc,
    retrieve_for_case,
    search_knowledge,
    seed_demo_knowledge,
)


@pytest.fixture
def knowledge_session(session):
    added = seed_demo_knowledge(session)
    session.commit()
    assert added == 10
    return session


def _titles(results):
    return [result["title"] for result in results]


def test_seed_is_idempotent(knowledge_session):
    session = knowledge_session
    assert seed_demo_knowledge(session) == 0
    session.commit()


@pytest.mark.parametrize(
    ("query", "expected_title"),
    [
        ("missing price currency", "Price and currency policy"),
        ("duplicate sku", "Duplicate SKU policy"),
        ("supplier contact email missing", "Supplier contact policy"),
        ("invalid email format", "Email format playbook"),
        ("negative stock quantity", "Negative stock playbook"),
        (
            "source file missing columns",
            "Source file completeness policy",
        ),
        (
            "Safety Footwear missing product name",
            "Safety Footwear supplier note",
        ),
        ("Workwear several issues", "Workwear category note"),
        (
            "restricted approval reason",
            "Catalog correction approval matrix",
        ),
        (
            "supplier draft tone deadline",
            "Supplier follow-up tone guide",
        ),
    ],
)
def test_expected_document_is_in_top_three(
    knowledge_session,
    query,
    expected_title,
):
    results = search_knowledge(knowledge_session, query=query, limit=3)
    assert expected_title in _titles(results)


def test_metadata_filters_are_applied(knowledge_session):
    results = search_knowledge(
        knowledge_session,
        query="supplier",
        doc_type="supplier_note",
        limit=5,
    )
    assert results
    assert all(result["doc_type"] == "supplier_note" for result in results)

    category_results = search_knowledge(
        knowledge_session,
        query="supplier",
        category="Workwear",
        limit=5,
    )
    assert [result["title"] for result in category_results] == [
        "Workwear category note"
    ]


def test_case_retrieval_returns_short_citable_snippets(session):
    ingest_catalog(session, load_demo_catalog(), filename="demo.csv")
    seed_demo_knowledge(session)
    session.commit()

    view = next(
        view
        for view in list_case_views(session)
        if view.exception.rule_id == "catalog.missing_name"
    )
    results = retrieve_for_case(session, view)

    assert 1 <= len(results) <= 3
    assert all(result["id"] for result in results)
    assert all(len(result["snippet"]) <= 300 for result in results)


def test_new_document_becomes_searchable(session):
    add_knowledge_doc(
        session,
        title="Escalation policy",
        doc_type="policy",
        content="Escalate unresolved high severity cases after two days.",
    )
    session.commit()

    results = search_knowledge(
        session,
        query="escalate high severity",
        limit=3,
    )
    assert "Escalation policy" in _titles(results)
