"""Login and first-administrator setup."""

from __future__ import annotations

import streamlit as st
from sqlalchemy.orm import Session

from services.auth import AuthError, authenticate, count_users, create_user
from services.db import session_scope
from services.db.models import User
from ui.auth import sign_in


def render() -> None:
    """Render sign-in, or first-run admin setup when no users exist."""
    st.title("CatalogOps AI")
    st.subheader("Human-in-the-loop catalog & order operations desk")

    with session_scope() as session:
        if count_users(session) == 0:
            user = _render_first_admin_setup(session)
        else:
            user = _render_sign_in(session)

    if user is not None:
        sign_in(user.id)
        st.rerun()

    st.caption(
        "Local demo authentication. Replace with SSO/OIDC before real data."
    )


def _render_first_admin_setup(session: Session) -> User | None:
    st.info(
        "No users exist yet. Create the first administrator to start. "
        "You can add operators and reviewers afterward in **Users**."
    )
    with st.form("first_admin_setup"):
        email = st.text_input("Email")
        display_name = st.text_input("Display name", value="Administrator")
        password = st.text_input("Password", type="password")
        confirm_password = st.text_input(
            "Confirm password",
            type="password",
        )
        submitted = st.form_submit_button(
            "Create administrator",
            type="primary",
        )

    if not submitted:
        return None
    if password != confirm_password:
        st.error("Passwords do not match.")
        return None
    try:
        return create_user(
            session,
            email=email,
            display_name=display_name,
            password=password,
            role="ADMIN",
        )
    except AuthError as exc:
        st.error(str(exc))
        return None


def _render_sign_in(session: Session) -> User | None:
    flash = st.session_state.pop("auth_flash", None)
    if flash:
        st.success(flash)

    with st.form("sign_in"):
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in", type="primary")

    if not submitted:
        return None

    user = authenticate(session, email=email, password=password)
    if user is None:
        st.error("Invalid email or password, or the account is inactive.")
    return user
