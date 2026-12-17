"""Case inbox and case detail."""

import json
from datetime import datetime

import pandas as pd
import streamlit as st

from services.agents import agent_for_case
from services.agents.repository import get_latest_agent_run, get_run_proposals
from services.auth import can, permission_for_risk
from services.cases import (
    ALLOWED_TRANSITIONS,
    InvalidTransition,
    add_case_note,
    get_case_audit,
    get_case_view,
    list_case_views,
    transition_case,
)
from services.db import session_scope
from services.db.models import User
from services.drafts import generate_supplier_draft, get_latest_draft
from services.governance import (
    ActionRejected,
    effective_risk,
    get_approval_for_proposal,
    record_approval,
)
from services.retrieval import retrieve_for_case
from services.skills import (
    approved_skills_for_rule,
    list_skill_matches_for_case,
    match_skills_for_case,
)

CASE_STATUSES = list(ALLOWED_TRANSITIONS)
SEVERITIES = ["high", "medium", "low"]


def _format_timestamp(value: datetime | None) -> str:
    if value is None:
        return ""
    return value.strftime("%Y-%m-%d %H:%M")


def _set_flash(message: str) -> None:
    st.session_state["case_flash"] = message


def render(user: User) -> None:
    """Render the case inbox and the selected case detail."""
    st.markdown("### Case inbox")

    flash = st.session_state.pop("case_flash", None)
    if flash:
        st.success(flash)

    with session_scope() as session:
        views = list_case_views(session)
        if not views:
            st.info(
                "No cases yet. Load a catalog in **Data intake** to create them."
            )
            return

        filter_columns = st.columns(3)

        with filter_columns[0]:
            selected_status = st.selectbox(
                "Status",
                ["All"] + CASE_STATUSES,
            )

        with filter_columns[1]:
            selected_severity = st.selectbox(
                "Severity",
                ["All"] + SEVERITIES,
            )

        with filter_columns[2]:
            rule_ids = sorted({view.exception.rule_id for view in views})
            selected_rule = st.selectbox("Rule", ["All"] + rule_ids)

        filtered = list_case_views(
            session,
            status=None if selected_status == "All" else selected_status,
            severity=(
                None if selected_severity == "All" else selected_severity
            ),
            rule_id=None if selected_rule == "All" else selected_rule,
        )

        if not filtered:
            st.warning("No cases match the selected filters.")
            return

        rows = [
            {
                "Case": view.case.id,
                "Status": view.case.status,
                "Severity": view.case.severity,
                "Rule": view.exception.rule_id,
                "Entity": view.exception.entity_id,
                "Source": view.source.filename,
                "Created": _format_timestamp(view.case.created_at),
            }
            for view in filtered
        ]
        st.dataframe(
            pd.DataFrame(rows),
            use_container_width=True,
            hide_index=True,
        )

        view_by_id = {view.case.id: view for view in filtered}
        selected_case_id = st.selectbox(
            "Select a case",
            list(view_by_id),
            format_func=lambda case_id: (
                f"#{case_id} · {view_by_id[case_id].case.status} · "
                f"{view_by_id[case_id].exception.rule_id} · "
                f"{view_by_id[case_id].exception.entity_id}"
            ),
        )
        view = get_case_view(session, selected_case_id)
        if view is None:
            st.error("The selected case no longer exists.")
            return

        retrieved = retrieve_for_case(session, view)

        left, right = st.columns([3, 2])

        with left:
            st.markdown(f"#### Case #{view.case.id}")
            st.write(f"**Status:** {view.case.status}")
            st.write(f"**Severity:** {view.case.severity}")
            st.write(f"**Rule:** `{view.exception.rule_id}`")
            st.write(f"**Entity:** {view.exception.entity_id}")
            st.write(f"**Source:** {view.source.filename}")
            st.write(
                f"**Created:** {_format_timestamp(view.case.created_at)}"
            )
            if view.case.closed_at:
                st.write(
                    f"**Closed:** {_format_timestamp(view.case.closed_at)}"
                )

            st.markdown("##### Evidence")
            st.json(view.exception.evidence_json)

            st.markdown("##### Retrieved context")
            if retrieved:
                for document in retrieved:
                    st.markdown(
                        f"**{document['title']}** · "
                        f"`doc:{document['id']}`"
                    )
                    st.caption(document["snippet"])
            else:
                st.caption("No matching knowledge documents.")

            approved_skills = approved_skills_for_rule(
                session,
                view.exception.rule_id,
            )
            if approved_skills:
                st.caption(
                    "Approved skills for this rule: "
                    + ", ".join(
                        f"skill:{skill.id} {skill.name} v{skill.version}"
                        for skill in approved_skills
                    )
                )

        changed = False

        with right:
            st.markdown("##### Status")
            allowed = sorted(
                ALLOWED_TRANSITIONS.get(view.case.status, set())
            )
            status_options = [view.case.status] + allowed
            new_status = st.selectbox(
                "Move to",
                status_options,
                key=f"status_{view.case.id}",
            )
            transition_reason = st.text_input(
                "Reason",
                key=f"status_reason_{view.case.id}",
            )
            if st.button(
                "Update status",
                key=f"status_button_{view.case.id}",
                disabled=not allowed,
            ):
                try:
                    transition_case(
                        session,
                        case_id=view.case.id,
                        new_status=new_status,
                        actor_id=user.email,
                        reason=transition_reason,
                    )
                    _set_flash(
                        f"Case #{view.case.id} moved to {new_status}."
                    )
                    changed = True
                except InvalidTransition as exc:
                    st.error(str(exc))

            st.markdown("##### Operator note")
            note = st.text_area(
                "Add a note",
                key=f"note_{view.case.id}",
                height=120,
            )
            if st.button(
                "Save note",
                key=f"note_button_{view.case.id}",
            ):
                try:
                    add_case_note(
                        session,
                        case_id=view.case.id,
                        note=note,
                        actor_id=user.email,
                    )
                    _set_flash(f"Note added to case #{view.case.id}.")
                    changed = True
                except ValueError as exc:
                    st.error(str(exc))

        st.markdown("##### Agent analysis")
        terminal = view.case.status in {
            "RESOLVED",
            "REJECTED",
            "DUPLICATE",
        }
        agent_label = (
            "Invoice"
            if (
                view.exception.entity_type == "invoice"
                or view.source.source_type == "invoice"
            )
            else "Catalog"
        )
        if st.button(
            f"Analyze with {agent_label} agent",
            key=f"analyze_{view.case.id}",
            disabled=terminal,
        ):
            try:
                if view.case.status == "OPEN":
                    transition_case(
                        session,
                        case_id=view.case.id,
                        new_status="AGENT_REVIEW",
                        actor_id=user.email,
                        reason="Agent analysis started",
                    )
                agent_for_case(view).analyze(
                    session,
                    case_id=view.case.id,
                    retrieved=retrieved,
                )
                match_skills_for_case(session, view)
                if view.case.status == "AGENT_REVIEW":
                    transition_case(
                        session,
                        case_id=view.case.id,
                        new_status="WAITING_HUMAN",
                        actor_id=user.email,
                        reason="Proposals ready for review",
                    )
                _set_flash(f"Agent analysis ready for case #{view.case.id}.")
                changed = True
            except Exception as exc:
                st.error(f"Agent analysis failed: {exc}")

        latest_run = get_latest_agent_run(session, case_id=view.case.id)
        if latest_run is None:
            st.info("No agent analysis yet.")
        else:
            st.write(f"**Diagnosis:** {latest_run.diagnosis}")
            st.write(f"**Confidence:** {latest_run.confidence}")
            st.write(f"**Impact:** {latest_run.impact}")
            if latest_run.used_fallback:
                st.warning(
                    "Rule-based fallback used: "
                    f"{latest_run.error or 'provider unavailable'}"
                )
            if latest_run.observation is not None:
                observation = latest_run.observation
                st.caption(
                    f"Agent run: {latest_run.agent} · {latest_run.status} · "
                    f"{observation.latency_ms} ms · "
                    f"{observation.provider or 'n/a'} / "
                    f"{observation.model or 'n/a'} · "
                    f"schema valid: {observation.schema_valid}"
                )

            skill_matches = list_skill_matches_for_case(
                session,
                view.case.id,
            )
            if skill_matches:
                st.markdown("##### Matched skills")
                for item in skill_matches:
                    st.caption(
                        f"skill:{item['skill_id']} {item['name']} "
                        f"v{item['version']} · {item['action_type']} · "
                        f"outcome: {item['outcome']}"
                    )

            proposals = get_run_proposals(session, latest_run.id)
            for proposal in proposals:
                risk = effective_risk(proposal.action_type)
                with st.expander(
                    f"{proposal.title} · {risk} · "
                    f"{proposal.action_type} · {proposal.status}"
                ):
                    st.write(f"**Rationale:** {proposal.rationale}")
                    st.json(proposal.payload_json)
                    if proposal.sources_json:
                        st.caption(
                            "Sources: " + ", ".join(proposal.sources_json)
                        )

                    approval = get_approval_for_proposal(
                        session, proposal.id
                    )
                    if approval is not None:
                        st.info(
                            f"{approval.decision} by {approval.approver_id}: "
                            f"{approval.rationale or 'no reason recorded'}"
                        )
                        continue

                    payload_text = st.text_area(
                        "Payload (editable JSON)",
                        value=json.dumps(
                            proposal.payload_json,
                            indent=2,
                        ),
                        key=f"payload_{proposal.id}",
                        height=140,
                    )
                    rationale = st.text_input(
                        "Decision reason",
                        key=f"approval_reason_{proposal.id}",
                    )
                    permission = permission_for_risk(risk)
                    can_approve = (
                        permission is not None and can(user, permission)
                    )
                    if not can_approve:
                        if risk == "forbidden":
                            st.caption("Forbidden actions cannot be approved.")
                        elif risk == "restricted":
                            st.caption(
                                "A reviewer or administrator must approve "
                                "this restricted action."
                            )
                        else:
                            st.caption(
                                "Your role cannot approve this action."
                            )
                    action_columns = st.columns(2)

                    with action_columns[0]:
                        if st.button(
                            "Approve & apply",
                            key=f"approve_{proposal.id}",
                            type="primary",
                            disabled=not can_approve,
                        ):
                            try:
                                edited_payload = json.loads(payload_text)
                                record_approval(
                                    session,
                                    proposal_id=proposal.id,
                                    decision="APPROVED",
                                    rationale=rationale,
                                    edited_payload=edited_payload,
                                    actor=user,
                                )
                                _set_flash(
                                    f"Proposal applied to case "
                                    f"#{view.case.id}."
                                )
                                changed = True
                            except (json.JSONDecodeError, ValueError) as exc:
                                st.error(str(exc))

                    with action_columns[1]:
                        if st.button(
                            "Reject",
                            key=f"reject_{proposal.id}",
                        ):
                            try:
                                record_approval(
                                    session,
                                    proposal_id=proposal.id,
                                    decision="REJECTED",
                                    rationale=rationale,
                                    actor=user,
                                )
                                _set_flash(
                                    f"Proposal rejected on case "
                                    f"#{view.case.id}."
                                )
                                changed = True
                            except (ActionRejected, ValueError) as exc:
                                st.error(str(exc))

        st.markdown("##### Supplier draft")
        if st.button(
            "Generate supplier draft",
            key=f"draft_{view.case.id}",
            disabled=terminal,
        ):
            try:
                generate_supplier_draft(
                    session,
                    case_id=view.case.id,
                    retrieved=retrieved,
                    actor_id=user.email,
                )
                _set_flash(f"Supplier draft created for case #{view.case.id}.")
                changed = True
            except Exception as exc:
                st.error(f"Could not generate draft: {exc}")

        latest_draft = get_latest_draft(session, view.case.id)
        if latest_draft is None:
            st.info("No supplier draft yet.")
        else:
            st.caption(
                f"{latest_draft.subject} · draft only, not sent"
            )
            st.text_area(
                "Draft body",
                value=latest_draft.body,
                height=220,
                key=f"draft_body_{latest_draft.id}",
            )
            st.download_button(
                "Download draft (.txt)",
                data=(
                    f"{latest_draft.subject}\n\n{latest_draft.body}"
                ).encode("utf-8"),
                file_name=(
                    f"supplier_draft_case_{view.case.id}_"
                    f"{latest_draft.id}.txt"
                ),
                mime="text/plain",
                key=f"download_draft_{latest_draft.id}",
            )

        st.markdown("##### Audit trail")
        audit_events = get_case_audit(session, view.case.id)
        audit_rows = [
            {
                "Time": _format_timestamp(event.created_at),
                "Actor": event.actor_id or event.actor_type,
                "Event": event.event_type,
                "Payload": json.dumps(event.payload_json, default=str),
            }
            for event in audit_events
        ]
        st.dataframe(
            pd.DataFrame(audit_rows),
            use_container_width=True,
            hide_index=True,
        )

    if changed:
        st.rerun()
