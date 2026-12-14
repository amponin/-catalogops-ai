"""Administrator user management."""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from services.auth import (
    ROLES,
    ROLE_LABELS,
    AuthError,
    can,
    create_user,
    list_users,
    reset_password,
    set_user_active,
    update_user_role,
)
from services.db import session_scope
from services.db.models import User


def _format_timestamp(value: datetime | None) -> str:
    if value is None:
        return ""
    return value.strftime("%Y-%m-%d %H:%M")


def render(user: User) -> None:
    """Render admin user management."""
    if not can(user, "user.manage"):
        st.error("Administrator access required.")
        return

    st.markdown("### Users")
    st.caption(
        "Local accounts and roles. Restricted approvals and skill decisions "
        "require a reviewer or administrator."
    )

    flash = st.session_state.pop("admin_flash", None)
    if flash:
        st.success(flash)

    changed = False
    with session_scope() as session:
        users = list_users(session, actor=user)

        with st.expander("Create a user", expanded=False):
            with st.form("create_user"):
                email = st.text_input("Email", key="new_user_email")
                display_name = st.text_input(
                    "Display name",
                    key="new_user_name",
                )
                role = st.selectbox(
                    "Role",
                    ROLES,
                    format_func=lambda value: ROLE_LABELS[value],
                    key="new_user_role",
                )
                password = st.text_input(
                    "Temporary password",
                    type="password",
                    key="new_user_password",
                )
                submitted = st.form_submit_button("Create user")
            if submitted:
                try:
                    created = create_user(
                        session,
                        email=email,
                        display_name=display_name,
                        password=password,
                        role=role,
                        actor=user,
                    )
                    st.session_state["admin_flash"] = (
                        f"Created {created.email} as {created.role}."
                    )
                    changed = True
                except AuthError as exc:
                    st.error(str(exc))

        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "ID": account.id,
                        "Email": account.email,
                        "Name": account.display_name,
                        "Role": account.role,
                        "Active": "Yes" if account.is_active else "No",
                        "Created": _format_timestamp(account.created_at),
                        "Last login": _format_timestamp(
                            account.last_login_at
                        ),
                    }
                    for account in users
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

        if not users:
            return

        users_by_id = {account.id: account for account in users}
        selected_id = st.selectbox(
            "Select a user",
            list(users_by_id),
            key="admin_selected_user",
            format_func=lambda account_id: (
                f"#{account_id} · {users_by_id[account_id].email} · "
                f"{users_by_id[account_id].role}"
                + (" · inactive" if not users_by_id[account_id].is_active else "")
            ),
        )
        target = users_by_id[selected_id]

        st.markdown(f"#### {target.display_name}")
        st.caption(f"{target.email} · account #{target.id}")

        role = st.selectbox(
            "Role",
            ROLES,
            index=ROLES.index(target.role),
            format_func=lambda value: ROLE_LABELS[value],
            key=f"admin_role_{target.id}",
        )
        action_columns = st.columns(2)
        with action_columns[0]:
            if st.button(
                "Update role",
                key=f"admin_update_role_{target.id}",
            ):
                try:
                    update_user_role(
                        session,
                        user_id=target.id,
                        role=role,
                        actor=user,
                    )
                    st.session_state["admin_flash"] = (
                        f"Updated {target.email} to {role}."
                    )
                    changed = True
                except AuthError as exc:
                    st.error(str(exc))

        with action_columns[1]:
            if target.is_active:
                if st.button(
                    "Deactivate",
                    key=f"admin_deactivate_{target.id}",
                ):
                    try:
                        set_user_active(
                            session,
                            user_id=target.id,
                            is_active=False,
                            actor=user,
                        )
                        st.session_state["admin_flash"] = (
                            f"Deactivated {target.email}."
                        )
                        changed = True
                    except AuthError as exc:
                        st.error(str(exc))
            else:
                if st.button(
                    "Reactivate",
                    key=f"admin_activate_{target.id}",
                ):
                    try:
                        set_user_active(
                            session,
                            user_id=target.id,
                            is_active=True,
                            actor=user,
                        )
                        st.session_state["admin_flash"] = (
                            f"Reactivated {target.email}."
                        )
                        changed = True
                    except AuthError as exc:
                        st.error(str(exc))

        with st.expander("Reset password"):
            with st.form(f"reset_password_{target.id}"):
                new_password = st.text_input(
                    "New password",
                    type="password",
                    key=f"admin_password_{target.id}",
                )
                reset = st.form_submit_button("Reset password")
            if reset:
                try:
                    reset_password(
                        session,
                        user_id=target.id,
                        password=new_password,
                        actor=user,
                    )
                    st.session_state["admin_flash"] = (
                        f"Password reset for {target.email}."
                    )
                    changed = True
                except AuthError as exc:
                    st.error(str(exc))

    if changed:
        st.rerun()
