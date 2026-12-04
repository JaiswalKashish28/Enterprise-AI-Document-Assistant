import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.databases.database import Base
import app.models  # noqa: F401
from app.models.user import User


@pytest.fixture
def database_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    try:
        yield session, engine
    finally:
        session.close()
        engine.dispose()


def test_user_table_schema(database_session):
    session, engine = database_session
    columns = {column["name"] for column in inspect(engine).get_columns("users")}

    assert columns == {"id", "email", "hashed_password", "is_active", "created_at"}


def test_create_and_read_user(database_session):
    session, _ = database_session
    user = User(email="user@example.com", hashed_password="hashed-password", is_active=True)

    session.add(user)
    session.commit()
    session.refresh(user)

    stored = session.query(User).filter_by(email="user@example.com").one()

    assert stored.id == user.id
    assert stored.email == "user@example.com"
    assert stored.hashed_password == "hashed-password"
    assert stored.is_active is True
    assert stored.created_at is not None


def test_email_must_be_unique(database_session):
    session, _ = database_session
    session.add(User(email="duplicate@example.com", hashed_password="hash-1"))
    session.commit()

    session.add(User(email="duplicate@example.com", hashed_password="hash-2"))

    with pytest.raises(IntegrityError):
        session.commit()
