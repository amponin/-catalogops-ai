"""Slice 8: skill clustering, proposal, approval and versioning."""

import pandas as pd

from services.agents import CatalogAgent
from services.cases import list_case_views, transition_case
from services.db.models import Skill
from services.governance import record_approval
from services.ingestion import ingest_catalog
from services.skills import (
    approve_skill,
    find_skill_candidates,
    list_skills,
    match_skills_for_case,
    propose_skill,
    reject_skill,
)


def _resolved_cases(session, actor, count=5, prefix="SKILL"):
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
    ingest_catalog(session, frame, filename="skills.csv")
    session.commit()

    def broken_generate(prompt, schema, *, system_prompt=None):
        raise RuntimeError("offline")

    views = [
        view
        for view in list_case_views(session)
        if view.exception.rule_id == "catalog.missing_name"
        and view.exception.entity_id.startswith(f"{prefix}-")
    ]
    assert len(views) == count

    for view in views:
        _, proposals = CatalogAgent(generate=broken_generate).analyze(
            session,
            case_id=view.case.id,
        )
        note = next(
            proposal
            for proposal in proposals
            if proposal.action_type == "add_note"
        )
        record_approval(
            session,
            proposal_id=note.id,
            decision="APPROVED",
            rationale="Logged the repeated finding",
            actor=actor,
        )
        transition_case(
            session,
            case_id=view.case.id,
            new_status="RESOLVED",
            actor_id=actor.email,
            reason="Handled by the same play",
        )
    session.commit()
    return views


def test_candidates_require_five_resolved_cases(session, operator):
    _resolved_cases(session, operator, count=4)
    assert find_skill_candidates(session) == []

    _resolved_cases(session, operator, count=1, prefix="EXTRA")
    candidates = find_skill_candidates(session)
    assert len(candidates) == 1
    assert candidates[0].rule_id == "catalog.missing_name"
    assert candidates[0].action_type == "add_note"
    assert candidates[0].case_count == 5
    assert len(candidates[0].example_case_ids) == 3


def test_propose_approve_and_match_skill(session, operator, reviewer):
    views = _resolved_cases(session, operator)
    candidate = find_skill_candidates(session)[0]

    def broken_generate(prompt, schema, *, system_prompt=None):
        raise RuntimeError("offline")

    skill = propose_skill(
        session,
        candidate=candidate,
        generate=broken_generate,
    )
    session.commit()

    assert skill.status == "PROPOSED"
    assert skill.version == 1
    assert skill.risk_tier == "safe"
    assert skill.source_rule_id == "catalog.missing_name"
    assert skill.trigger_json["action_type"] == "add_note"

    approve_skill(session, skill_id=skill.id, actor=reviewer)
    session.commit()

    assert skill.status == "APPROVED"
    assert skill.approved_at is not None

    matched = match_skills_for_case(session, views[0])
    session.commit()
    assert [item.id for item in matched] == [skill.id]
    assert skill.hit_count == 1


def test_new_version_supersedes_previous(session, operator, reviewer):
    _resolved_cases(session, operator)
    candidate = find_skill_candidates(session)[0]

    def broken_generate(prompt, schema, *, system_prompt=None):
        raise RuntimeError("offline")

    first = propose_skill(
        session,
        candidate=candidate,
        generate=broken_generate,
    )
    approve_skill(session, skill_id=first.id, actor=reviewer)
    session.commit()

    second = propose_skill(
        session,
        candidate=candidate,
        generate=broken_generate,
    )
    approve_skill(session, skill_id=second.id, actor=reviewer)
    session.commit()

    assert first.version == 1
    assert second.version == 2
    assert first.status == "SUPERSEDED"
    assert second.status == "APPROVED"


def test_rejected_skill_is_not_matched(session, operator, reviewer):
    views = _resolved_cases(session, operator)
    candidate = find_skill_candidates(session)[0]

    def broken_generate(prompt, schema, *, system_prompt=None):
        raise RuntimeError("offline")

    skill = propose_skill(
        session,
        candidate=candidate,
        generate=broken_generate,
    )
    reject_skill(session, skill_id=skill.id, actor=reviewer)
    session.commit()

    assert skill.status == "REJECTED"
    assert match_skills_for_case(session, views[0]) == []
    assert len(list_skills(session, status="REJECTED")) == 1
    assert isinstance(skill, Skill)
