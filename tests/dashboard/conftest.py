"""Fixtures for Dash integration tests.

The autouse `_setup_db` fixture from tests/conftest.py is overridden here with
a no-op so that the module-scoped `dash_db_url` fixture manages the database
lifetime instead of resetting it before every test.
"""

from __future__ import annotations

import asyncio
from datetime import date

import pytest

# ---------------------------------------------------------------------------
# Suppress warnings from Selenium / Dash internals that we don't control
# ---------------------------------------------------------------------------

pytestmark = [
    pytest.mark.filterwarnings("ignore::DeprecationWarning"),
    pytest.mark.filterwarnings("ignore::ResourceWarning"),
    pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning"),
    pytest.mark.filterwarnings("ignore::pytest.PytestUnraisableExceptionWarning"),
]

_DASH_PIPELINE_DOT = """\
digraph test_pipeline {
    input_file  [type=input,  label="input_file",  file_format="FITS"];
    my_stage    [type=stage,  label="my_stage",    python_path="rail.MyStage"];
    output_file [type=output, label="output_file", file_format="HDF5"];
    input_file -> my_stage    [arg_name="input"];
    my_stage   -> output_file;
}
"""


@pytest.fixture(autouse=True)
def _setup_db():
    """No-op: dashboard tests use the module-scoped dash_db_url fixture."""
    yield


@pytest.fixture(scope="module")
def dash_db_url(tmp_path_factory):
    """Create a file-backed SQLite DB with one pipeline + variant + instance."""
    from tisserande.db.base import Base, close_db, init_db

    db_dir = tmp_path_factory.mktemp("dash_db")
    db_path = db_dir / "dash.db"
    dot_path = db_dir / "test_pipeline.dot"
    dot_path.write_text(_DASH_PIPELINE_DOT)
    url = f"sqlite+aiosqlite:///{db_path}"

    import plombiere  # noqa: F401 — trigger node-type registration

    asyncio.run(close_db())
    init_db(url)

    async def _create_tables():
        from macon.db.session import get_session

        async with get_session() as session:
            conn = await session.connection()
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(_create_tables())

    from plombiere.ceci_pipeline_dot import register_pipeline_from_dot
    from plombiere.local_sync import ceci_pipeline_instance as inst_ops
    from plombiere.local_sync import ceci_pipeline_variant as variant_ops
    from tisserande.local_sync.associations import association as assoc_ops
    from tisserande.local_sync.edges import edge as edge_ops
    from tisserande.local_sync.nodes import node as node_ops

    pipeline_row, _, _ = register_pipeline_from_dot(
        dot_path, name="test_pipeline", version="1.0"
    )
    variant_row = variant_ops.create_row(
        name="test_variant",
        extra_description="",
        overrides={},
        ceci_pipeline_id=pipeline_row.id_,
    )
    instance_row = inst_ops.create_row(
        run_date=date(2026, 1, 1),
        ceci_pipeline_variant_id=variant_row.id_,
        status="success",
    )

    stage_call = node_ops.create_row(
        node_type="ceci_stage_call",
        name="my_stage",
        python_path="rail.MyStage",
        status="success",
    )
    input_node = node_ops.create_row(
        node_type="ceci_file",
        file_path="/data/input.fits",
        creator="external",
        description="input:input",
    )
    output_node = node_ops.create_row(
        node_type="ceci_file",
        file_path="/data/output.hdf5",
        creator="my_stage",
        description="output:output",
    )

    edge_ops.create_row(from_id=input_node.uid_, to_id=stage_call.uid_)
    edge_ops.create_row(from_id=stage_call.uid_, to_id=output_node.uid_)

    for n in (stage_call, input_node, output_node):
        assoc_ops.create_row(node_id=n.uid_, graph_id=instance_row.uid_)

    asyncio.run(close_db())
    return url


@pytest.fixture(scope="module")
def dash_app(dash_db_url):
    """Module-scoped Dash app pointing at the test DB."""
    from plombiere.backend import BackendProvider, BackendSettings

    BackendProvider.reset()
    provider = BackendProvider.get()
    provider.configure(BackendSettings(db_url=dash_db_url))
    provider.initialize()

    from plombiere.dashboard.app import create_app

    app = create_app(debug=False)
    yield app
    BackendProvider.reset()
