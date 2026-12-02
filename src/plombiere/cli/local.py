"""Local (direct DB) CRUD CLI for all plombiere tables."""
from __future__ import annotations

import click
from macon.cli.local.base import make_table_group

# Importing from plombiere.local_sync causes plombiere/__init__.py to run,
# registering all CECI tables with tisserande's Base.
from plombiere.local_sync import (
    ceci_file_type,
    ceci_pipeline,
    ceci_pipeline_instance,
    ceci_pipeline_variant,
    ceci_stage,
)
from tisserande import local_sync as ts_sync


@click.group(name="local")
@click.option(
    "--db-url",
    default="sqlite+aiosqlite:///plombiere.db",
    envvar="PLOMBIERE_DB_URL",
    show_default=True,
    help="SQLAlchemy async database URL",
)
@click.pass_context
def local(ctx: click.Context, db_url: str) -> None:
    """Direct database CRUD operations (local access)."""
    import sqlalchemy as sa
    from sqlalchemy.pool import NullPool
    from tisserande.db.base import Base, init_db

    ctx.ensure_object(dict)
    ctx.obj["db_url"] = db_url
    init_db(db_url, poolclass=NullPool)
    # DDL via a temporary sync engine to avoid event-loop conflicts
    sync_url = db_url.replace("+aiosqlite", "")
    engine = sa.create_engine(sync_url)
    Base.metadata.create_all(engine)
    engine.dispose()


# Plombiere-specific tables
local.add_command(make_table_group("ceci-pipeline", ceci_pipeline, "Manage CECI pipeline definitions"))
local.add_command(make_table_group("ceci-pipeline-variant", ceci_pipeline_variant, "Manage CECI pipeline variants"))
local.add_command(make_table_group("ceci-pipeline-instance", ceci_pipeline_instance, "Manage CECI pipeline instances"))
local.add_command(make_table_group("ceci-stage", ceci_stage, "Manage CECI stage templates"))
local.add_command(make_table_group("ceci-file-type", ceci_file_type, "Manage CECI file type templates"))

# Tisserande base tables
local.add_command(make_table_group("node", ts_sync.node, "Manage provenance nodes"))
local.add_command(make_table_group("edge-template", ts_sync.edge_template, "Manage edge templates"))
local.add_command(make_table_group("edge", ts_sync.edge, "Manage provenance edges"))
local.add_command(make_table_group("assoc-template", ts_sync.assoc_template, "Manage assoc templates"))
local.add_command(make_table_group("association", ts_sync.association, "Manage node–graph associations"))
