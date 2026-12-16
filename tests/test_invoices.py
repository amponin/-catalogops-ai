"""Slice 6: invoice ingestion, invoice rules and the Invoice agent."""

from collections import Counter

from sqlalchemy import func, select

from services.agents import InvoiceAgent, agent_for_case
from services.cases import list_case_views
from services.data_loader import load_demo_invoices
from services.db.models import Invoice
from services.governance import record_approval
from services.ingestion import ingest_invoices
from services.validation import validate_invoices


def test_invoice_rules_on_demo_file():
    issues = validate_invoices(load_demo_invoices())
    counts = Counter(issue["rule_id"] for issue in issues)

    assert len(issues) == 8
    assert counts["invoice.duplicate_invoice_number"] == 2
    assert counts["invoice.invalid_quantity"] == 2
    assert counts["invoice.invalid_total"] == 1
    assert counts["invoice.missing_supplier"] == 1
    assert counts["invoice.invalid_currency"] == 1
    assert counts["invoice.invalid_due_date"] == 1


def test_invoice_ingestion_creates_cases_and_rows(session):
    result = ingest_invoices(
        session,
        load_demo_invoices(),
        filename="sample_invoices.csv",
    )
    session.commit()

    assert result.source.source_type == "invoice"
    assert result.source.row_count == 7
    assert len(result.invoices) == 7
    assert len(result.exceptions) == 8
    assert len(result.cases) == 8
    assert session.scalar(select(func.count()).select_from(Invoice)) == 7
    assert all(
        case.severity in {"high", "medium"} for case in result.cases
    )


def test_duplicate_invoice_ingestion_reuses_source(session):
    first = ingest_invoices(
        session,
        load_demo_invoices(),
        filename="first.csv",
    )
    session.commit()

    second = ingest_invoices(
        session,
        load_demo_invoices(),
        filename="renamed.csv",
    )
    session.commit()

    assert first.created is True
    assert second.created is False
    assert second.source.id == first.source.id
    assert second.invoices == []
    assert second.exceptions == []
    assert session.scalar(select(func.count()).select_from(Invoice)) == 7


def test_invoice_missing_columns_routes_to_invoice_agent(session):
    invoices = load_demo_invoices().drop(columns=["due_date"])
    ingest_invoices(session, invoices, filename="missing_due_date.csv")
    session.commit()

    view = list_case_views(session)[0]
    assert view.exception.rule_id == "invoice.missing_columns"
    assert view.exception.entity_type == "source"
    assert agent_for_case(view).name == "invoice"


def test_invoice_agent_uses_invoice_fallback(session):
    ingest_invoices(
        session,
        load_demo_invoices(),
        filename="sample_invoices.csv",
    )
    session.commit()
    view = next(
        view
        for view in list_case_views(session)
        if view.exception.rule_id == "invoice.invalid_total"
    )

    def broken_generate(prompt, schema, *, system_prompt=None):
        raise RuntimeError("offline")

    run, proposals = InvoiceAgent(generate=broken_generate).analyze(
        session,
        case_id=view.case.id,
    )
    session.commit()

    assert run.agent == "invoice"
    assert run.used_fallback is True
    assert any(
        proposal.action_type == "update_invoice_field"
        for proposal in proposals
    )
    assert any(proposal.risk_tier == "safe" for proposal in proposals)


def test_approved_duplicate_mark_updates_invoice(session, reviewer):
    ingest_invoices(
        session,
        load_demo_invoices(),
        filename="sample_invoices.csv",
    )
    session.commit()
    view = next(
        view
        for view in list_case_views(session)
        if view.exception.rule_id
        == "invoice.duplicate_invoice_number"
    )

    def broken_generate(prompt, schema, *, system_prompt=None):
        raise RuntimeError("offline")

    _, proposals = InvoiceAgent(generate=broken_generate).analyze(
        session,
        case_id=view.case.id,
    )
    session.commit()
    proposal = next(
        proposal
        for proposal in proposals
        if proposal.action_type == "mark_invoice_duplicate"
    )

    _, result = record_approval(
        session,
        proposal_id=proposal.id,
        decision="APPROVED",
        rationale="Supplier confirmed this line is duplicated",
        edited_payload={"entity_id": "INV-1002"},
        actor=reviewer,
    )
    session.commit()

    invoice = session.scalar(
        select(Invoice)
        .where(Invoice.invoice_number == "INV-1002")
        .order_by(Invoice.id.desc())
    )
    assert result["status"] == "DUPLICATE"
    assert invoice.status == "DUPLICATE"


def test_approved_invoice_correction_updates_value(session, reviewer):
    ingest_invoices(
        session,
        load_demo_invoices(),
        filename="sample_invoices.csv",
    )
    session.commit()
    view = next(
        view
        for view in list_case_views(session)
        if view.exception.rule_id == "invoice.invalid_total"
    )

    def broken_generate(prompt, schema, *, system_prompt=None):
        raise RuntimeError("offline")

    _, proposals = InvoiceAgent(generate=broken_generate).analyze(
        session,
        case_id=view.case.id,
    )
    session.commit()
    proposal = next(
        proposal
        for proposal in proposals
        if proposal.action_type == "update_invoice_field"
    )

    record_approval(
        session,
        proposal_id=proposal.id,
        decision="APPROVED",
        rationale="Supplier corrected the total",
        edited_payload={
            "entity_id": "INV-1004",
            "field": "total",
            "value": 159.96,
        },
        actor=reviewer,
    )
    session.commit()

    invoice = session.scalar(
        select(Invoice).where(Invoice.invoice_number == "INV-1004")
    )
    assert float(invoice.total) == 159.96
