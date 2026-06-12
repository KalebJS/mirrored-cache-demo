from sqlmodel import create_engine, Session, SQLModel
from app.config import settings

remote_engine = create_engine(settings.remote_db_url, echo=False)
local_engine = create_engine(settings.local_db_url, echo=False)

def create_tables_remote():
    SQLModel.metadata.create_all(remote_engine)

def create_tables_local():
    SQLModel.metadata.create_all(local_engine)

def get_remote_session():
    with Session(remote_engine) as session:
        yield session

def get_local_session():
    with Session(local_engine) as session:
        yield session

from app.cache import MirroredCache

cache = MirroredCache(remote_engine, local_engine)
