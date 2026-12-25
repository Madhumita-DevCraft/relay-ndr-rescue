import os

from alembic import context
from sqlalchemy import create_engine

with create_engine(os.environ["DATABASE_URL"], hide_parameters=True).connect() as db:
    context.configure(connection=db)
    with context.begin_transaction():
        context.run_migrations()
