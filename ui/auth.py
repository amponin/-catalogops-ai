"""Streamlit session helpers for the authenticated user."""

from __future__ import annotations

import streamlit as st
from sqlalchemy.orm import Session

from services.db.models import User

SESSION_USER_KEY = "auth_user_id"


def get_current_user(session: Session) -> User | None:
    """Return the signed-in active user, clearing stale sessions."""
    user_id = st.session_state.get(SESSION_USER_KEY)
    if user_id is None:
        return None
    user = session.get(User, user_id)
    if user is None or not user.is_active:
        st.session_state.pop(SESSION_USER_KEY, None)
        return None
    return user


def sign_in(user_id: int) -> None:
    """Store the authenticated user id in the Streamlit session."""
    st.session_state[SESSION_USER_KEY] = user_id


def sign_out() -> None:
    """Clear the authenticated user from the Streamlit session."""
    st.session_state.pop(SESSION_USER_KEY, None)
    st.session_state["auth_flash"] = "You have been signed out."
