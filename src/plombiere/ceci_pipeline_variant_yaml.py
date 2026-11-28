"""Register a CeciPipelineVariant from a pipeline-overrides YAML file.

Usage::

    from plombiere.ceci_pipeline_variant_yaml import register_pipeline_variant_from_yaml
    from tisserande.db.base import init_db

    init_db("sqlite+aiosqlite:///my.db")
    variant = register_pipeline_variant_from_yaml(
        pipeline_name="pipeline",
        overrides_yaml="pipeline_overrides.yml",
        variant_name="4band",
    )
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError as exc:  # pragma: no cover
    raise ImportError("PyYAML is required: pip install pyyaml") from exc

from .local_sync import ceci_pipeline as _pipeline_ops
from .local_sync import ceci_pipeline_variant as _variant_ops
from .models import CeciPipelineVariant


def _load_overrides(overrides_yaml: Path | str) -> dict[str, Any]:
    path = Path(overrides_yaml)
    with path.open() as fh:
        raw = yaml.safe_load(fh) or {}
    return {k: v for k, v in raw.items() if isinstance(v, dict)}


def register_pipeline_variant_from_yaml(
    pipeline_name: str,
    overrides_yaml: Path | str,
    variant_name: str,
    version: str = "1.0",
    description: str | None = None,
    extra_description: str = "",
) -> CeciPipelineVariant:
    """Create a CeciPipelineVariant row from a YAML overrides file.

    Parameters
    ----------
    pipeline_name:
        Name of the base ``CeciPipeline`` to attach this variant to.
    overrides_yaml:
        Path to a YAML file whose top-level keys are stage names and whose
        values are config dicts (same format as ``pipeline_config.yml``).
    variant_name:
        Name stored on the ``CeciPipelineVariant`` record.
    version:
        Version string for the variant record.
    description:
        Optional free-text description.
    extra_description:
        Additional description field specific to variants.

    Returns
    -------
    The newly created ``CeciPipelineVariant``.

    Raises
    ------
    ValueError
        If no pipeline with *pipeline_name* is found in the database.
    """
    pipelines = [p for p in _pipeline_ops.get_rows() if p.name == pipeline_name]
    if not pipelines:
        raise ValueError(f"No CeciPipeline named {pipeline_name!r} found in the database.")
    pipeline = pipelines[0]

    overrides = _load_overrides(overrides_yaml)

    row = _variant_ops.create_row(
        name=variant_name,
        version=version,
        description=description,
        extra_description=extra_description,
        overrides=overrides,
        ceci_pipeline_id=pipeline.id_,
    )
    return CeciPipelineVariant.model_validate(row)
