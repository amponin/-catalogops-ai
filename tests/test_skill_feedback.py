"""Slice 14: skill feedback loop, effectiveness and context injection."""

import pandas as pd
from sqlalchemy import func, select

from services.agents import CatalogAgent
from services.cases import get_case_audit, list_case_views, transition_case
from services.db.models import AgentRun, Skill, utcnow
from services.governance import record_approval
from services.ingestion import ingest_catalog
from services.metrics import get_metrics
from services.skills import (
    SkillCandidate,
    approve_skill,
    find_skill_candidates,
    get_skill_stats,
    list_skill_matches_for_case,
    match_skills_for_case,
    propose_skill,
)


def _ingest_missing_name_cases(session, *, count=1, prefix="FB"):
    frame = pd.DataFrame(
        [
            {
                "sku": f"{prefix}-{index}",
                "name": "",
                "category": "Tools",
                "price": 10.0,
                "currency": "EUR",
                "stock": 3,
                "supplier_email": "supplier@example.com",
            }
            for index in range(count)
        ]
    )
    ingest_catalog(session, frame, filename=f"{prefix.lower()}.csv")
    session.flush()
    return [
        view
        for view in list_case_views(session)
        if view.exception.rule_id == "catalog.missing_name"
        and view.exception.entity_id.startswith(f"{prefix}-")
    ]


def _analyze(session, view):
    def broken_generate(prompt, schema, *, system_prompt=None):
        raise RuntimeError("offline")

    return CatalogAgent(generate=broken_generate).analyze(
        session,
        case_id=view.case.id,
    )


def _approved_skill(session, *, name, rule_id="catalog.missing_name"):
    skill = Skill(
        name=name,
        trigger_json={"rule_id": rule_id, "action_type": "add_note"},
        action_json={
            "action_type": "add_note",
            "summary": "Offer add_note as the default resolution path.",
        },
        risk_tier="safe",
        version=1,
        status="APPROVED",
        examples_json=[],
        hit_count=0,
        source_rule_id=rule_id,
        action_type="add_note",
        approved_at=utcnow(),
    )
    session.add(skill)
    session.flush()
    return skill


def test_skill_match_is_idempotent_and_links_proposal(session):
    view = _ingest_missing_name_cases(session, prefix="IDEM")[0]
    skill = _approved_skill(
        session,
        name="Resolve catalog.missing_name with add_note",
    )
    _, proposals = _analyze(session, view)
    note = next(
        proposal
        for proposal in proposals
        if proposal.action_type == "add_note"
    )

    first = match_skills_for_case(session, view)
    second = match_skills_for_case(session, view)
    session.commit()

    assert [item.id for item in first] == [skill.id]
    assert [item.id for item in second] == [skill.id]
    assert skill.hit_count == 1
    matches = list_skill_matches_for_case(session, view.case.id)
    assert len(matches) == 1
    assert matches[0]["proposal_id"] == note.id
    assert matches[0]["outcome"] == "PENDING"
    events = get_case_audit(session, view.case.id)
    assert sum(
        1 for event in events if event.event_type == "skill.matched"
    ) == 1


def test_approval_records_skill_feedback_outcomes_and_stats(
    session,
    reviewer,
):
    views = _ingest_missing_name_cases(session, count=3, prefix="OUT")
    skill = _approved_skill(
        session,
        name="Resolve catalog.missing_name with add_note",
    )

    for index, view in enumerate(views):
        _, proposals = _analyze(session, view)
        note = next(
            proposal
            for proposal in proposals
            if proposal.action_type == "add_note"
        )
        match_skills_for_case(session, view)
        if index == 0:
            record_approval(
                session,
                proposal_id=note.id,
                decision="APPROVED",
                rationale="Accepted as proposed",
                actor=reviewer,
            )
        elif index == 1:
            record_approval(
                session,
                proposal_id=note.id,
                decision="APPROVED",
                rationale="Accepted with a custom note",
                edited_payload={"note": "Custom operator note"},
                actor=reviewer,
            )
        else:
            record_approval(
                session,
                proposal_id=note.id,
                decision="REJECTED",
                rationale="Not the right play",
                actor=reviewer,
            )
    session.commit()

    outcomes = {
        item["case_id"]: item["outcome"]
        for view in views
        for item in list_skill_matches_for_case(session, view.case.id)
    }
    assert sorted(outcomes.values()) == ["ACCEPTED", "EDITED", "REJECTED"]

    stats = get_skill_stats(session, skill.id)
    assert stats is not None
    assert stats.hits == 3
    assert stats.accepted == 1
    assert stats.edited == 1
    assert stats.rejected == 1
    assert stats.pending == 0
    assert stats.approval_rate == 0.667
    assert stats.edit_rate == 0.333
    assert stats.health == "review"

    metrics = get_metrics(session)
    assert metrics["skill_outcomes"] == {
        "ACCEPTED": 1,
        "EDITED": 1,
        "REJECTED": 1,
    }
    assert metrics["skill_pending"] == 0
    assert metrics["skill_approval_rate"] == 0.667
    assert metrics["skill_edit_rate"] == 0.333
    feedback_events = [
        event
        for view in views
        for event in get_case_audit(session, view.case.id)
        if event.event_type == "skill.feedback_recorded"
    ]
    assert len(feedback_events) == 3


def test_match_after_approval_immediately_records_outcome(
    session,
    reviewer,
):
    view = _ingest_missing_name_cases(session, prefix="LATE")[0]
    skill = _approved_skill(
        session,
        name="Resolve catalog.missing_name with add_note",
    )
    _, proposals = _analyze(session, view)
    note = next(
        proposal
        for proposal in proposals
        if proposal.action_type == "add_note"
    )
    record_approval(
        session,
        proposal_id=note.id,
        decision="APPROVED",
        rationale="Approved before skill matching",
        actor=reviewer,
    )

    match_skills_for_case(session, view)
    session.commit()

    matches = list_skill_matches_for_case(session, view.case.id)
    assert len(matches) == 1
    assert matches[0]["skill_id"] == skill.id
    assert matches[0]["outcome"] == "ACCEPTED"
    stats = get_skill_stats(session, skill.id)
    assert stats is not None
    assert stats.hits == 1
    assert stats.accepted == 1


def test_approved_skill_is_injected_into_future_agent_context(session):
    view = _ingest_missing_name_cases(session, prefix="CTX")[0]
    prompts: list[str] = []

    def capture_generate(prompt, schema, *, system_prompt=None):
        prompts.append(prompt)
        raise RuntimeError("offline")

    first_run, _ = CatalogAgent(generate=capture_generate).analyze(
        session,
        case_id=view.case.id,
    )
    skill = _approved_skill(
        session,
        name="Resolve catalog.missing_name with add_note",
    )
    second_run, _ = CatalogAgent(generate=capture_generate).analyze(
        session,
        case_id=view.case.id,
    )
    session.commit()

    assert second_run.id != first_run.id
    assert session.scalar(select(func.count()).select_from(AgentRun)) == 2
    assert skill.name in prompts[-1]
    assert "Offer add_note as the default resolution path." in prompts[-1]


def test_new_skill_version_receives_previous_feedback(session):
    _approved_skill(
        session,
        name="Resolve catalog.missing_name with add_note",
    )
    prompts: list[str] = []

    def capture_generate(prompt, schema, *, system_prompt=None):
        prompts.append(prompt)
        raise RuntimeError("offline")

    candidate = SkillCandidate(
        rule_id="catalog.missing_name",
        action_type="add_note",
        case_count=5,
        example_case_ids=[],
    )
    proposal = propose_skill(
        session,
        candidate=candidate,
        generate=capture_generate,
    )
    session.commit()

    assert proposal.version == 2
    assert "previous_skill_feedback" in prompts[-1]
    assert '"previous_version": 1' in prompts[-1]


def test_candidate_exposes_active_approved_version(session, reviewer):
    views = _ingest_missing_name_cases(session, count=5, prefix="CAND")
    for view in views:
        _, proposals = _analyze(session, view)
        note = next(
            proposal
            for proposal in proposals
            if proposal.action_type == "add_note"
        )
        record_approval(
            session,
            proposal_id=note.id,
            decision="APPROVED",
            rationale="Repeated safe note",
            actor=reviewer,
        )
        transition_case(
            session,
            case_id=view.case.id,
            new_status="RESOLVED",
            actor_id=reviewer.email,
            reason="Handled",
        )
    session.flush()

    candidate = find_skill_candidates(session)[0]
    assert candidate.active_skill_version is None

    def broken_generate(prompt, schema, *, system_prompt=None):
        raise RuntimeError("offline")

    skill = propose_skill(
        session,
        candidate=candidate,
        generate=broken_generate,
    )
    approve_skill(session, skill_id=skill.id, actor=reviewer)
    session.flush()

    updated = find_skill_candidates(session)[0]
    assert updated.active_skill_version == 1
