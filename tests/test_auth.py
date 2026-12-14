"""Slice 11: local authentication, roles and permissions."""

import pytest

from services.auth import (
    AuthError,
    PermissionDenied,
    authenticate,
    can,
    count_users,
    create_user,
    ensure_bootstrap_admin,
    hash_password,
    list_users,
    reset_password,
    set_user_active,
    update_user_role,
    verify_password,
)
from services.db.models import AuditEvent
from sqlalchemy import select


def test_password_hash_roundtrip_and_rejects_wrong_password():
    encoded = hash_password("correct-horse")

    assert encoded != "correct-horse"
    assert verify_password("correct-horse", encoded) is True
    assert verify_password("wrong-horse", encoded) is False
    assert verify_password("correct-horse", "not-a-valid-hash") is False


def test_first_user_must_be_admin_then_admin_required(session):
    with pytest.raises(AuthError, match="first user"):
        create_user(
            session,
            email="operator@example.com",
            display_name="Operator",
            password="operator-password",
            role="OPERATOR",
        )

    admin = create_user(
        session,
        email="admin@example.com",
        display_name="Admin",
        password="admin-password",
        role="ADMIN",
    )
    assert count_users(session) == 1

    with pytest.raises(PermissionDenied, match="administrator"):
        create_user(
            session,
            email="operator@example.com",
            display_name="Operator",
            password="operator-password",
            role="OPERATOR",
        )

    operator = create_user(
        session,
        email="Operator@Example.com",
        display_name="Operator",
        password="operator-password",
        role="OPERATOR",
        actor=admin,
    )
    assert operator.email == "operator@example.com"

    with pytest.raises(AuthError, match="already exists"):
        create_user(
            session,
            email="OPERATOR@example.com",
            display_name="Duplicate",
            password="operator-password",
            role="OPERATOR",
            actor=admin,
        )


def test_authenticate_updates_last_login_and_audits(session, admin):
    user = authenticate(
        session,
        email="ADMIN@EXAMPLE.COM",
        password="admin-password",
    )

    assert user is not None
    assert user.id == admin.id
    assert user.last_login_at is not None
    event = session.scalar(
        select(AuditEvent).where(AuditEvent.event_type == "auth.login")
    )
    assert event is not None
    assert event.actor_id == "admin@example.com"

    assert (
        authenticate(
            session,
            email="admin@example.com",
            password="wrong-password",
        )
        is None
    )


def test_operator_permissions_and_admin_only_user_management(
    session, operator, reviewer, admin
):
    assert can(operator, "proposal.decide_safe") is True
    assert can(operator, "proposal.decide_review") is True
    assert can(operator, "proposal.decide_restricted") is False
    assert can(reviewer, "proposal.decide_restricted") is True
    assert can(reviewer, "skill.approve") is True
    assert can(reviewer, "user.manage") is False
    assert can(admin, "user.manage") is True

    with pytest.raises(PermissionDenied, match="user.manage"):
        list_users(session, actor=operator)
    assert len(list_users(session, actor=admin)) == 3


def test_last_admin_cannot_be_demoted_or_deactivated(session, admin):
    with pytest.raises(AuthError, match="last active administrator"):
        update_user_role(
            session,
            user_id=admin.id,
            role="OPERATOR",
            actor=admin,
        )
    with pytest.raises(AuthError, match="your own account"):
        set_user_active(
            session,
            user_id=admin.id,
            is_active=False,
            actor=admin,
        )


def test_admin_can_change_role_deactivate_and_reset_password(
    session, admin, operator
):
    update_user_role(
        session,
        user_id=operator.id,
        role="REVIEWER",
        actor=admin,
    )
    assert operator.role == "REVIEWER"

    reset_password(
        session,
        user_id=operator.id,
        password="new-operator-password",
        actor=admin,
    )
    assert verify_password("new-operator-password", operator.password_hash)

    set_user_active(
        session,
        user_id=operator.id,
        is_active=False,
        actor=admin,
    )
    assert operator.is_active is False
    assert (
        authenticate(
            session,
            email=operator.email,
            password="new-operator-password",
        )
        is None
    )


def test_bootstrap_admin_from_environment(session, monkeypatch):
    monkeypatch.setenv(
        "CATALOPS_BOOTSTRAP_ADMIN_EMAIL",
        "bootstrap@example.com",
    )
    monkeypatch.setenv(
        "CATALOPS_BOOTSTRAP_ADMIN_PASSWORD",
        "bootstrap-password",
    )
    monkeypatch.setenv("CATALOPS_BOOTSTRAP_ADMIN_NAME", "Bootstrap Admin")

    user = ensure_bootstrap_admin(session)
    assert user is not None
    assert user.email == "bootstrap@example.com"
    assert user.role == "ADMIN"

    assert ensure_bootstrap_admin(session) is None
    assert count_users(session) == 1
