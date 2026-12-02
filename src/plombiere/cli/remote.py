"""Remote (HTTP API) CRUD CLI for all plombiere tables."""
from __future__ import annotations

from typing import Any

import click
from macon.cli.remote.base import make_table_group

from plombiere import models
from tisserande import models as ts_models


class _AsyncStub:
    """Minimal stub providing the attributes CliRemoteOperations reads in __init__."""

    def __init__(self, table_name: str, response_model: type) -> None:
        self.table_name = table_name
        self.response_model = response_model


class _DynamicRemoteOps:
    """Proxy that lazily builds SyncRemoteOperations from the current click context.

    make_table_group() calls ops_factory() at definition time and reads
    .async_ops.{table_name,response_model} from the returned object.  The
    actual HTTP operations are only created when a command is invoked, so
    --base-url from the parent group is available in the click context.
    """

    def __init__(self, table_name: str, response_model: type, create_model: type) -> None:
        # Eagerly available for CliRemoteOperations.__init__
        self.async_ops = _AsyncStub(table_name, response_model)
        self._table_name = table_name
        self._response_model = response_model
        self._create_model = create_model

    def _make_ops(self) -> Any:
        from macon.remote_async.base import AsyncRemoteOperations
        from macon.remote_sync.base import SyncRemoteOperations

        ctx = click.get_current_context(silent=True)
        obj: dict[str, Any] = {}
        if ctx is not None:
            root = ctx.find_root()
            if root.obj:
                obj = root.obj

        async_ops: AsyncRemoteOperations[Any, Any] = AsyncRemoteOperations(
            obj.get("base_url", "http://localhost:8000"),
            self._table_name,
            self._response_model,
            self._create_model,
            timeout=float(obj.get("timeout", 30.0)),
            auth_token=obj.get("auth_token"),
        )
        return SyncRemoteOperations(async_ops)

    def __getattr__(self, name: str) -> Any:
        def _method(*args: Any, **kwargs: Any) -> Any:
            return getattr(self._make_ops(), name)(*args, **kwargs)

        return _method


def _ops(table_name: str, response_model: type, create_model: type) -> _DynamicRemoteOps:
    return _DynamicRemoteOps(table_name, response_model, create_model)


@click.group(name="remote")
@click.option(
    "--base-url",
    default="http://localhost:8000",
    envvar="PLOMBIERE_API_URL",
    show_default=True,
    help="Base URL of the plombiere API server",
)
@click.option(
    "--timeout",
    type=float,
    default=30.0,
    show_default=True,
    help="Request timeout in seconds",
)
@click.option(
    "--auth-token",
    default=None,
    envvar="PLOMBIERE_AUTH_TOKEN",
    help="Authentication token for API requests",
)
@click.pass_context
def remote(
    ctx: click.Context,
    base_url: str,
    timeout: float,
    auth_token: str | None,
) -> None:
    """Remote API CRUD operations (HTTP access to a running plombiere server)."""
    ctx.ensure_object(dict)
    ctx.obj["base_url"] = base_url
    ctx.obj["timeout"] = timeout
    ctx.obj["auth_token"] = auth_token


# Plombiere-specific tables
remote.add_command(make_table_group(
    "ceci-pipeline",
    lambda: _ops("ceci-pipeline", models.CeciPipeline, models.CeciPipelineCreate),
    "Manage CECI pipeline definitions",
))
remote.add_command(make_table_group(
    "ceci-pipeline-variant",
    lambda: _ops("ceci-pipeline-variant", models.CeciPipelineVariant, models.CeciPipelineVariantCreate),
    "Manage CECI pipeline variants",
))
remote.add_command(make_table_group(
    "ceci-pipeline-instance",
    lambda: _ops("ceci-pipeline-instance", models.CeciPipelineInstance, models.CeciPipelineInstanceCreate),
    "Manage CECI pipeline instances",
))
remote.add_command(make_table_group(
    "ceci-stage",
    lambda: _ops("ceci-stage", models.CeciStage, models.CeciStageCreate),
    "Manage CECI stage templates",
))
remote.add_command(make_table_group(
    "ceci-file-type",
    lambda: _ops("ceci-file-type", models.CeciFileType, models.CeciFileTypeCreate),
    "Manage CECI file type templates",
))

# Tisserande base tables
remote.add_command(make_table_group(
    "node",
    lambda: _ops("node", ts_models.Node, ts_models.NodeCreate),
    "Manage provenance nodes",
))
remote.add_command(make_table_group(
    "edge-template",
    lambda: _ops("edge-template", ts_models.EdgeTemplate, ts_models.EdgeTemplateCreate),
    "Manage edge templates",
))
remote.add_command(make_table_group(
    "edge",
    lambda: _ops("edge", ts_models.Edge, ts_models.EdgeCreate),
    "Manage provenance edges",
))
remote.add_command(make_table_group(
    "assoc-template",
    lambda: _ops("assoc-template", ts_models.AssocTemplate, ts_models.AssocTemplateCreate),
    "Manage assoc templates",
))
remote.add_command(make_table_group(
    "association",
    lambda: _ops("association", ts_models.Association, ts_models.AssociationCreate),
    "Manage node–graph associations",
))
