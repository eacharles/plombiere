"""FastAPI application for the plombiere API server."""
from __future__ import annotations

import os

from fastapi import FastAPI
from macon.router.base import create_table_router


def create_app() -> FastAPI:
    """Create the plombiere FastAPI application."""
    import plombiere  # noqa: F401 — registers CECI tables with tisserande Base
    from tisserande.db.base import init_db

    db_url = os.environ.get("PLOMBIERE_DB_URL", "sqlite+aiosqlite:///plombiere.db")
    init_db(db_url)

    from plombiere.local_async import (
        ceci_file_type,
        ceci_pipeline,
        ceci_pipeline_instance,
        ceci_pipeline_variant,
        ceci_stage,
    )
    from tisserande.local_async import (
        assoc_template,
        association,
        edge,
        edge_template,
        node,
    )

    app = FastAPI(
        title="plombiere",
        description="Execution provenance tracking for CECI pipelines",
    )

    # Plombiere-specific tables
    app.include_router(create_table_router("ceci-pipeline", ceci_pipeline))
    app.include_router(create_table_router("ceci-pipeline-variant", ceci_pipeline_variant))
    app.include_router(create_table_router("ceci-pipeline-instance", ceci_pipeline_instance))
    app.include_router(create_table_router("ceci-stage", ceci_stage))
    app.include_router(create_table_router("ceci-file-type", ceci_file_type))

    # Tisserande base tables
    app.include_router(create_table_router("node", node))
    app.include_router(create_table_router("edge-template", edge_template))
    app.include_router(create_table_router("edge", edge))
    app.include_router(create_table_router("assoc-template", assoc_template))
    app.include_router(create_table_router("association", association))

    return app
