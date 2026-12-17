from services.data_loader import load_demo_catalog, load_demo_invoices
from services.ingestion import ingest_catalog, ingest_invoices
from services.overview import get_workspace_overview
from services.retrieval import seed_demo_knowledge


def test_empty_overview_has_zero_counts(session):
    overview = get_workspace_overview(session)

    assert overview.cases_total == 0
    assert overview.open_cases == 0
    assert overview.closed_cases == 0
    assert overview.sources == 0
    assert overview.knowledge_docs == 0
    assert overview.agent_runs == 0
    assert overview.skills_approved == 0
    assert overview.pending_skill_matches == 0
    assert overview.drafts == 0


def test_overview_counts_ingested_sources_and_knowledge(session):
    catalog_result = ingest_catalog(
        session,
        load_demo_catalog(),
        filename="demo_catalog.csv",
    )
    invoice_result = ingest_invoices(
        session,
        load_demo_invoices(),
        filename="sample_invoices.csv",
    )
    added_docs = seed_demo_knowledge(session)

    overview = get_workspace_overview(session)

    assert overview.cases_total == len(catalog_result.cases) + len(
        invoice_result.cases
    )
    assert overview.open_cases == overview.cases_total
    assert overview.sources == 2
    assert overview.knowledge_docs == added_docs == 10
    assert overview.skills_approved == 0
    assert overview.pending_skill_matches == 0

    duplicate = ingest_catalog(
        session,
        load_demo_catalog(),
        filename="demo_catalog.csv",
    )
    assert duplicate.created is False
    assert get_workspace_overview(session).cases_total == overview.cases_total
