import sqlite3
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

engine = sa.create_engine("sqlite://")
with engine.begin() as conn:
    print("select 1:", conn.execute(sa.select(sa.literal(1))).scalar_one())
    ctx = MigrationContext.configure(conn)
    ops = Operations(ctx)
    ops.create_table("t", sa.Column("id", sa.Integer, primary_key=True), sa.Column("v", sa.Text), sqlite_strict=True)
    ops.add_column("t", sa.Column("w", sa.Text))
    cols = [c["name"] for c in sa.inspect(conn).get_columns("t")]
    print("alembic create_table/add_column on STRICT sqlite table, columns:", cols)
    print("sqlite version:", conn.execute(sa.text("select sqlite_version()")).scalar_one())
print("sqlite3 module version:", sqlite3.sqlite_version, "| has Connection.setconfig:", hasattr(sqlite3.Connection, "setconfig"), "| has set_authorizer:", hasattr(sqlite3.Connection, "set_authorizer"))
