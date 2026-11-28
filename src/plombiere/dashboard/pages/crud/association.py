"""Runtime associations page — links nodes to pipeline instance graphs."""

import dash
from tisserande.models.associations import Association, AssociationCreate

from plombiere.dashboard.pages.crud._base import CrudPageConfig, make_crud_layout, register_crud_callbacks

dash.register_page(__name__, path="/crud/association", name="Associations")

config = CrudPageConfig(
    entity_name="association",
    display_name="Associations",
    response_model=Association,
    create_model=AssociationCreate,
    table_columns=["node_id", "graph_id"],
    has_create=False,
)

layout = make_crud_layout(config)
register_crud_callbacks(config)
