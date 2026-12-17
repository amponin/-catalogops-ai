"""Skill candidates, proposals and approval."""

import json

import pandas as pd
import streamlit as st

from services.auth import can
from services.db import session_scope
from services.db.models import User
from services.skills import (
    approve_skill,
    find_skill_candidates,
    get_skill_stats_map,
    list_skill_matches_for_skill,
    list_skills,
    propose_skill,
    reject_skill,
)


def render(user: User) -> None:
    st.markdown("### Skills")
    st.caption(
        "Skills are reusable resolution patterns. Proposals never apply "
        "themselves; an operator approves every version."
    )

    flash = st.session_state.pop("skill_flash", None)
    if flash:
        st.success(flash)

    changed = False

    with session_scope() as session:
        st.markdown("#### Candidates")
        candidates = find_skill_candidates(session, min_cases=5)
        if candidates:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Rule": candidate.rule_id,
                            "Action": candidate.action_type,
                            "Resolved cases": candidate.case_count,
                            "Approved version": (
                                f"v{candidate.active_skill_version}"
                                if candidate.active_skill_version
                                else ""
                            ),
                            "Examples": ", ".join(
                                f"#{case_id}"
                                for case_id in candidate.example_case_ids
                            ),
                        }
                        for candidate in candidates
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )

            labels = {
                f"{candidate.rule_id} · {candidate.action_type} · "
                f"{candidate.case_count} cases": candidate
                for candidate in candidates
            }
            selected_label = st.selectbox(
                "Select a candidate",
                list(labels),
                key="skill_candidate",
            )
            if st.button("Propose skill", key="skill_propose"):
                try:
                    skill = propose_skill(
                        session,
                        candidate=labels[selected_label],
                    )
                    st.session_state["skill_flash"] = (
                        f"Proposed '{skill.name}' v{skill.version}."
                    )
                    changed = True
                except Exception as exc:
                    st.error(str(exc))
        else:
            st.info(
                "No candidate yet. A skill needs at least 5 resolved cases "
                "with the same rule and approved action."
            )

        st.markdown("#### Proposed and approved skills")
        skills = list_skills(session)
        if not skills:
            st.info("No skills yet.")
        else:
            stats_by_id = get_skill_stats_map(
                session,
                [skill.id for skill in skills],
            )
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "ID": skill.id,
                            "Name": skill.name,
                            "Version": skill.version,
                            "Status": skill.status,
                            "Risk": skill.risk_tier,
                            "Hits": stats_by_id[skill.id].hits,
                            "Accepted": stats_by_id[skill.id].accepted,
                            "Edited": stats_by_id[skill.id].edited,
                            "Rejected": stats_by_id[skill.id].rejected,
                            "Pending": stats_by_id[skill.id].pending,
                            "Approval": _percent(
                                stats_by_id[skill.id].approval_rate
                            ),
                            "Edit rate": _percent(
                                stats_by_id[skill.id].edit_rate
                            ),
                            "Health": stats_by_id[skill.id].health,
                            "Rule": skill.source_rule_id or "",
                            "Action": skill.action_type or "",
                        }
                        for skill in skills
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )

            skill_by_id = {skill.id: skill for skill in skills}
            selected_skill_id = st.selectbox(
                "Select a skill",
                list(skill_by_id),
                key="skill_detail",
                format_func=lambda skill_id: (
                    f"#{skill_id} · {skill_by_id[skill_id].name} "
                    f"v{skill_by_id[skill_id].version} "
                    f"({skill_by_id[skill_id].status})"
                ),
            )
            skill = skill_by_id[selected_skill_id]
            stats = stats_by_id[skill.id]
            st.write(f"**Risk:** {skill.risk_tier}")
            st.write(f"**Trigger:** {json.dumps(skill.trigger_json)}")
            st.write(f"**Action:** {json.dumps(skill.action_json)}")
            st.write(
                f"**Effectiveness:** {stats.hits} hits · "
                f"{stats.accepted} accepted · {stats.edited} edited · "
                f"{stats.rejected} rejected · {stats.pending} pending"
            )
            st.write(
                f"**Approval rate:** {_percent(stats.approval_rate)} · "
                f"**Edit rate:** {_percent(stats.edit_rate)} · "
                f"**Health:** {stats.health}"
            )
            if stats.health == "review":
                st.warning(
                    "This skill is frequently edited or rejected; "
                    "consider revising it in a new version."
                )
            recent_matches = list_skill_matches_for_skill(
                session,
                skill.id,
            )
            if recent_matches:
                st.caption("Recent skill matches")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Case": item["case_id"],
                                "Action": item["action_type"],
                                "Outcome": item["outcome"],
                                "Proposal": item["proposal_id"] or "",
                            }
                            for item in recent_matches
                        ]
                    ),
                    use_container_width=True,
                    hide_index=True,
                )
            if skill.examples_json:
                st.json(skill.examples_json)

            if skill.status == "PROPOSED":
                can_decide = can(user, "skill.approve")
                if not can_decide:
                    st.caption(
                        "A reviewer or administrator must approve or reject "
                        "skill proposals."
                    )
                columns = st.columns(2)
                with columns[0]:
                    if st.button(
                        "Approve skill",
                        key=f"skill_approve_{skill.id}",
                        type="primary",
                        disabled=not can_decide,
                    ):
                        try:
                            approve_skill(
                                session,
                                skill_id=skill.id,
                                actor=user,
                            )
                            st.session_state["skill_flash"] = (
                                f"Approved '{skill.name}' v{skill.version}."
                            )
                            changed = True
                        except ValueError as exc:
                            st.error(str(exc))
                with columns[1]:
                    if st.button(
                        "Reject skill",
                        key=f"skill_reject_{skill.id}",
                        disabled=not can_decide,
                    ):
                        try:
                            reject_skill(
                                session,
                                skill_id=skill.id,
                                actor=user,
                            )
                            st.session_state["skill_flash"] = (
                                f"Rejected '{skill.name}'."
                            )
                            changed = True
                        except ValueError as exc:
                            st.error(str(exc))

    if changed:
        st.rerun()


def _percent(value: float | None) -> str:
    return f"{value:.0%}" if value is not None else "n/a"
