"""CLI entry point for the Plombiere dashboard."""

from importlib.metadata import version as _pkg_version

import click

from plombiere.cli.local import local
from plombiere.cli.remote import remote

__version__ = _pkg_version("plombiere")


@click.group()
@click.version_option(__version__)
def cli() -> None:
    """Plombiere provenance dashboard."""


cli.add_command(local)
cli.add_command(remote)


@cli.command(name="dashboard")
@click.option("--port", default=8050, type=int, help="HTTP port to listen on")
@click.option("--debug", is_flag=True, default=False, help="Enable Dash debug / hot-reload")
@click.option(
    "--db-url",
    default="sqlite+aiosqlite:///plombiere.db",
    help="SQLAlchemy async database URL",
)
def dashboard(port: int, debug: bool, db_url: str) -> None:  # noqa: FBT001
    """Launch the Plombiere dashboard."""
    from plombiere.app import main
    main(port=port, debug=debug, db_url=db_url)


@cli.command(name="register-variant")
@click.argument("pipeline_name")
@click.argument("overrides_yaml", type=click.Path(exists=True, dir_okay=False))
@click.option("--variant-name", default=None, help="Name for the variant (default: stem of YAML file)")
@click.option("--version", default="1.0", show_default=True, help="Version string")
@click.option("--description", default=None, help="Optional description")
@click.option("--extra-description", default="", help="Extra description field")
@click.option(
    "--db-url",
    default="sqlite+aiosqlite:///plombiere.db",
    help="SQLAlchemy async database URL",
)
def register_variant(
    pipeline_name: str,
    overrides_yaml: str,
    variant_name: str | None,
    version: str,
    description: str | None,
    extra_description: str,
    db_url: str,
) -> None:
    """Register a pipeline variant from OVERRIDES_YAML into the database.

    PIPELINE_NAME  Name of the base CeciPipeline already in the DB.\n
    OVERRIDES_YAML Path to a YAML file mapping stage names to config dicts.
    """
    from pathlib import Path

    import plombiere  # noqa: F401 — registers CECI tables
    from tisserande.db.base import init_db

    init_db(db_url)

    from plombiere.ceci_pipeline_variant_yaml import register_pipeline_variant_from_yaml

    name = variant_name or Path(overrides_yaml).stem
    variant = register_pipeline_variant_from_yaml(
        pipeline_name=pipeline_name,
        overrides_yaml=overrides_yaml,
        variant_name=name,
        version=version,
        description=description,
        extra_description=extra_description,
    )
    click.echo(
        f"Registered variant '{variant.name}' (id={variant.id_}) "
        f"for pipeline '{pipeline_name}' with {len(variant.overrides)} stage overrides."
    )


@cli.command(name="serve")
@click.option("--host", default="0.0.0.0", show_default=True, help="Host to bind to")
@click.option("--port", default=8000, type=int, show_default=True, help="API server port")
@click.option("--reload/--no-reload", default=False, show_default=True, help="Enable auto-reload")
@click.option(
    "--db-url",
    default="sqlite+aiosqlite:///plombiere.db",
    envvar="PLOMBIERE_DB_URL",
    show_default=True,
    help="SQLAlchemy async database URL",
)
def serve(host: str, port: int, reload: bool, db_url: str) -> None:  # noqa: FBT001
    """Start the plombiere API server (FastAPI + uvicorn).

    Exposes REST endpoints for all plombiere and tisserande tables.
    The remote CLI subcommand talks to this server.
    """
    import os

    import uvicorn

    os.environ["PLOMBIERE_DB_URL"] = db_url
    uvicorn.run(
        "plombiere.router.app:create_app",
        host=host,
        port=port,
        reload=reload,
        factory=True,
    )
