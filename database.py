from collections.abc import Generator

from sqlalchemy import create_engine, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from config import settings

engine = create_async_engine(settings.sqlalchemy_database_url,pool_size=20,max_overflow=25,pool_pre_ping=True,)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
