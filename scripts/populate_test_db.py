"""Populate a test database from pipeline DOT files and provenance YAML logs.

Run from the project root::

    python scripts/populate_test_db.py               # creates test.db
    python scripts/populate_test_db.py my.db         # custom path
    python scripts/populate_test_db.py --overwrite   # delete and recreate
    python scripts/populate_test_db.py --logs-dir logs/   # explicit logs dir
    python scripts/populate_test_db.py --variant my_variant  # pick a specific variant

**Pipeline templates** (run first):

Place one or more ``pipeline*.dot`` files in the project root; each is
registered as a separate pipeline.  Stage nodes (box/rect shape) become
``CeciStage`` templates and file nodes (ellipse shape) become
``CeciFileType`` templates.

For each ``pipeline*.dot`` file, any ``pipeline*_overrides.yml`` files with
a matching stem prefix are registered as pipeline variants.

**Provenance logs** (run second, optional):

If a ``logs/`` directory exists (or ``--logs-dir`` is set), every
``*_provenance.yml`` file inside is ingested:

  - A ``CeciStageCall`` node is created for each stage execution.
  - ``CeciFile`` nodes are created for each input / output file path.
  - Directed edges are written: ``input_file → stage_call → output_file``.
  - Stage calls are linked to their ``CeciStage`` template when found.
  - A ``CeciPipelineInstance`` is created to group the run, and all nodes
    are associated to it via the ``association`` table.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).parent.parent

_STATUS_MAP: dict[str, str] = {
    "completed": "success",
    "complete": "success",
    "success": "success",
    "failed": "failure",
    "failure": "failure",
    "running": "running",
    "pending": "pending",
}


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value))
    except (ValueError, TypeError):
        return None


def main(db_path: Path, *, overwrite: bool, logs_dir: Path | None, variant_name: str | None = None) -> None:
    if overwrite and db_path.exists():
        db_path.unlink()
        print(f"Deleted existing {db_path}")

    import sqlalchemy as sa

    import plombiere  # noqa: F401 — registers CECI tables
    from tisserande.db.base import Base, init_db

    db_url = f"sqlite+aiosqlite:///{db_path.resolve()}"
    init_db(db_url)

    sync_url = db_url.replace("+aiosqlite", "")
    engine = sa.create_engine(sync_url)
    Base.metadata.create_all(engine)
    engine.dispose()

    print(f"Initialised database: {db_path}")

    # ------------------------------------------------------------------
    # Register every pipeline*.dot file found in the project root
    # ------------------------------------------------------------------
    from plombiere.ceci_pipeline_dot import register_pipeline_from_dot

    dot_files = sorted(ROOT.glob("pipeline*.dot"))
    if not dot_files:
        print("No pipeline*.dot files found in project root — skipping pipeline registration.")
    else:
        for dot_file in dot_files:
            pipeline_yaml = next(
                (p for p in (dot_file.with_suffix(".yaml"), dot_file.with_suffix(".yml")) if p.exists()),
                None,
            )
            if pipeline_yaml:
                print(f"  Using pipeline YAML: {pipeline_yaml.name}")
            pipeline, stages, file_types = register_pipeline_from_dot(
                dot_file, name=dot_file.stem, version="1.0",
                pipeline_yaml=pipeline_yaml,
            )
            print(
                f"Registered '{pipeline.name}': "
                f"{len(stages)} stage templates, {len(file_types)} file type templates"
            )

    # ------------------------------------------------------------------
    # Register pipeline variants from pipeline*_overrides.yml files
    # ------------------------------------------------------------------
    from plombiere.ceci_pipeline_variant_yaml import register_pipeline_variant_from_yaml

    overrides_files = sorted(ROOT.glob("pipeline*_overrides.yml"))
    if overrides_files:
        for overrides_file in overrides_files:
            pipeline_name = overrides_file.stem.replace("_overrides", "")
            variant_name = overrides_file.stem
            try:
                variant = register_pipeline_variant_from_yaml(
                    pipeline_name=pipeline_name,
                    overrides_yaml=overrides_file,
                    variant_name=variant_name,
                    version="1.0",
                )
                print(
                    f"Registered variant '{variant.name}' for pipeline '{pipeline_name}': "
                    f"{len(variant.overrides)} stage overrides"
                )
            except ValueError as exc:
                print(f"  Skipping {overrides_file.name}: {exc}")

    # ------------------------------------------------------------------
    # Ingest provenance logs → CeciStageCall + CeciFile + edges
    # ------------------------------------------------------------------
    effective_logs_dir = logs_dir if logs_dir is not None else ROOT / "logs"
    if not effective_logs_dir.is_dir():
        if logs_dir is not None:
            print(f"Warning: --logs-dir {logs_dir} not found, skipping log ingestion.")
        # else silently skip — logs/ is optional
    else:
        _ingest_logs(effective_logs_dir, variant_name=variant_name)

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    from plombiere.local_sync import ceci_pipeline as pipeline_ops
    from plombiere.local_sync import ceci_pipeline_variant as variant_ops
    from tisserande.local_sync import node_template
    from tisserande.local_sync.nodes import node as node_ops

    print()
    print("=== Summary ===")
    print(f"  pipelines      : {len(pipeline_ops.get_rows())}")
    print(f"  variants       : {len(variant_ops.get_rows())}")
    print(f"  node templates : {len(node_template.get_rows())}")
    print(f"  nodes          : {len(node_ops.get_rows())}")
    print(f"  db             : {db_path.resolve()}")


def _ingest_logs(logs_dir: Path, variant_name: str | None = None) -> None:
    """Create CeciStageCall / CeciFile nodes, edges, and a CeciPipelineInstance from provenance YAMLs."""
    import yaml
    from datetime import date as _date

    from plombiere.local_sync import ceci_file_type as ft_ops
    from plombiere.local_sync import ceci_pipeline_instance as inst_ops
    from plombiere.local_sync import ceci_pipeline_variant as variant_ops
    from plombiere.local_sync import ceci_stage as stage_ops
    from tisserande.local_sync import edge_template as et_ops
    from tisserande.local_sync import node_template as nt_ops
    from tisserande.local_sync.associations import association as assoc_ops
    from tisserande.local_sync.edges import edge as edge_ops
    from tisserande.local_sync.nodes import node as node_ops

    # Build stage-name → template id lookup
    stage_templates: dict[str, int] = {
        s.name: s.id_ for s in stage_ops.get_rows() if s.name
    }

    # Build file-type-name → template id lookup
    file_type_map: dict[str, int] = {
        ft.name: ft.id_ for ft in ft_ops.get_rows() if ft.name
    }

    # Build stage_name → input file type names via edge templates.
    # Used when {role}_{stage_name} doesn't exist (e.g. shared external inputs).
    nt_id_to_name: dict[int, str] = {r.id_: r.name for r in nt_ops.get_rows() if r.name}
    stage_input_fts: dict[str, list[str]] = {}  # stage_name → [input file type names]
    for et in et_ops.get_rows():
        from_name = nt_id_to_name.get(et.from_id, "")
        to_name = nt_id_to_name.get(et.to_id, "")
        if from_name in file_type_map and to_name in stage_templates:
            stage_input_fts.setdefault(to_name, []).append(from_name)

    prov_files = sorted(logs_dir.glob("*_provenance.yml"))
    if not prov_files:
        print(f"No *_provenance.yml files found in {logs_dir} — skipping log ingestion.")
        return

    print(f"Ingesting {len(prov_files)} provenance files from {logs_dir}")

    # -- Load all YAML upfront to compute instance-level timing ----------------
    all_prov: list[tuple[Path, dict]] = []
    for prov_file in prov_files:
        with prov_file.open() as fh:
            all_prov.append((prov_file, yaml.safe_load(fh) or {}))

    all_starts = [t for _, p in all_prov if (t := _parse_dt(p.get("start_time")))]
    all_ends   = [t for _, p in all_prov if (t := _parse_dt(p.get("end_time")))]
    earliest_start = min(all_starts) if all_starts else None
    latest_end     = max(all_ends)   if all_ends   else None
    run_date = earliest_start.date() if earliest_start else _date.today()

    # -- Find the pipeline variant to attach to --------------------------------
    variants = variant_ops.get_rows()
    variant = None
    if variant_name:
        matches = [v for v in variants if v.name == variant_name]
        if matches:
            variant = matches[0]
        else:
            print(f"  Warning: variant '{variant_name}' not found in DB; using first available.")
    if variant is None and variants:
        variant = variants[0]

    # -- Create the CeciPipelineInstance ---------------------------------------
    instance = None
    if variant is not None:
        instance = inst_ops.create_row(
            run_date=run_date,
            ceci_pipeline_variant_id=variant.id_,
            status="success",
            start_time=earliest_start,
            end_time=latest_end,
        )
        print(
            f"  Created CeciPipelineInstance uid={instance.uid_}"
            f"  run_date={run_date}  variant='{variant.name}'"
        )
    else:
        print("  Warning: no pipeline variants in DB; CeciPipelineInstance will not be created.")

    # -- Create nodes, edges, and associations ---------------------------------
    # Deduplicate CeciFile nodes by file_path so that a file produced by one
    # stage and consumed by another maps to the same node, giving a connected DAG.
    file_cache: dict[str, Any] = {}   # file_path → uid_
    associated_uids: set[Any] = set() # guard against duplicate association rows

    n_stage_calls = 0
    n_files = 0
    n_file_reuses = 0
    n_edges = 0
    n_assoc = 0

    def _assoc(node_uid: Any) -> None:
        nonlocal n_assoc
        if instance is not None and node_uid not in associated_uids:
            assoc_ops.create_row(node_id=node_uid, graph_id=instance.uid_)
            associated_uids.add(node_uid)
            n_assoc += 1

    def _get_or_create_file(
        file_path: str, creator: str, description: str, node_template_id: int | None = None
    ) -> Any:
        nonlocal n_files, n_file_reuses
        if file_path in file_cache:
            n_file_reuses += 1
            return file_cache[file_path]
        file_node = node_ops.create_row(
            node_type="ceci_file",
            file_path=file_path,
            creator=creator,
            description=description,
            node_template_id=node_template_id,
        )
        uid = file_node.uid_
        file_cache[file_path] = uid
        n_files += 1
        return uid

    for prov_file, prov in all_prov:
        stage_name: str = prov.get("stage_name") or prov_file.stem.replace("_provenance", "")
        class_name: str | None = prov.get("class_name")
        status: str = _STATUS_MAP.get(str(prov.get("status", "pending")).lower(), "pending")

        start_time = _parse_dt(prov.get("start_time"))
        end_time = _parse_dt(prov.get("end_time"))
        duration: float | None = (
            (end_time - start_time).total_seconds() if start_time and end_time else None
        )

        config: dict | None = prov.get("config") or None
        inputs: dict[str, str] = {k: str(v) for k, v in (prov.get("inputs") or {}).items() if v}
        outputs: dict[str, str] = {k: str(v) for k, v in (prov.get("outputs") or {}).items() if v}

        template_id: int | None = stage_templates.get(stage_name)

        stage_call = node_ops.create_row(
            node_type="ceci_stage_call",
            node_template_id=template_id,
            name=stage_name,
            python_path=class_name,
            status=status,
            start_time=start_time,
            end_time=end_time,
            duration_seconds=duration,
            config=config,
        )
        _assoc(stage_call.uid_)
        n_stage_calls += 1

        for role, file_path in inputs.items():
            # Try {role}_{stage_name} first; fall back to edge-template lookup for external inputs.
            ft_id = file_type_map.get(f"{role}_{stage_name}")
            if ft_id is None and file_path not in file_cache:
                candidates = stage_input_fts.get(stage_name, [])
                # Narrow by role prefix first (handles stages with multiple input file types)
                role_prefix = f"{role}_"
                matching = [c for c in candidates if c.startswith(role_prefix)]
                best = matching if matching else candidates
                if len(best) == 1:
                    ft_id = file_type_map[best[0]]
            in_uid = _get_or_create_file(file_path, "external", f"input:{role}", node_template_id=ft_id)
            edge_ops.create_row(from_id=in_uid, to_id=stage_call.uid_)
            _assoc(in_uid)
            n_edges += 1

        for role, file_path in outputs.items():
            ft_id = file_type_map.get(f"{role}_{stage_name}")
            out_uid = _get_or_create_file(file_path, stage_name, f"output:{role}", node_template_id=ft_id)
            edge_ops.create_row(from_id=stage_call.uid_, to_id=out_uid)
            _assoc(out_uid)
            n_edges += 1

        tpl_note = f" (template id={template_id})" if template_id else ""
        print(f"  {stage_name}{tpl_note}: {len(inputs)} inputs, {len(outputs)} outputs, status={status}")

    print(
        f"  → {n_stage_calls} stage calls, {n_files} unique files "
        f"({n_file_reuses} reused), {n_edges} edges, {n_assoc} associations"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", nargs="?", default="test.db", help="SQLite database path (default: test.db)")
    parser.add_argument("--overwrite", action="store_true", help="Delete db before populating")
    parser.add_argument(
        "--logs-dir", default=None, type=Path, metavar="DIR",
        help="Directory of *_provenance.yml files (default: logs/ in project root if present)",
    )
    parser.add_argument(
        "--variant", default=None, metavar="NAME",
        help="Pipeline variant name for the CeciPipelineInstance (default: first variant in DB)",
    )
    args = parser.parse_args()

    db_path = Path(args.db)
    if db_path.exists() and not args.overwrite:
        print(f"Error: {db_path} already exists. Use --overwrite to replace it.", file=sys.stderr)
        sys.exit(1)

    main(db_path, overwrite=args.overwrite, logs_dir=args.logs_dir, variant_name=args.variant)
