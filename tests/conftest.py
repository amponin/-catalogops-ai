import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from services.auth import create_user
from services.db.models import Base


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as db_session:
        yield db_session


@pytest.fixture
def admin(session):
    return create_user(
        session,
        email="admin@example.com",
        display_name="Admin",
        password="admin-password",
        role="ADMIN",
    )


@pytest.fixture
def operator(session, admin):
    return create_user(
        session,
        email="operator@example.com",
        display_name="Operator",
        password="operator-password",
        role="OPERATOR",
        actor=admin,
    )


@pytest.fixture
def reviewer(session, admin):
    return create_user(
        session,
        email="reviewer@example.com",
        display_name="Reviewer",
        password="reviewer-password",
        role="REVIEWER",
        actor=admin,
    )
