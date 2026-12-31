"""SQL-first schema history. Do not autogenerate drops from empty ORM metadata."""

from logging.config import fileConfig

from alembic import context
from flask import current_app

fileConfig(context.config.config_file_name)
engine = current_app.extensions["migrate"].db.engine


def run():
    if context.is_offline_mode():
        context.configure(url=engine.url, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
    else:
        with engine.connect() as connection:
            context.configure(connection=connection)
            with context.begin_transaction():
                context.run_migrations()


run()
