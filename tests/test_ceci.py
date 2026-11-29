"""Tests for CECI pipeline tables and node type registration."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
import yaml

from plombiere.models import (
    CeciPipeline,
    CeciPipelineCreate,
    CeciPipelineInstance,
    CeciPipelineInstanceCreate,
    CeciPipelineVariant,
    CeciPipelineVariantCreate,
)
from plombiere.models.nodes import CeciFileCreate, CeciStageCallCreate
from plombiere.models.types import CeciNodeType
from tisserande.db.utils import uuid7
from tisserande.models.types import ExecutionStatus


# ---------------------------------------------------------------------------
# Model tests
# ---------------------------------------------------------------------------


class TestCeciPipelineModels:
    def test_pipeline_create(self):
        obj = CeciPipelineCreate(name="pz", description="Photo-z", structure={"stages": []}, config={})
        assert obj.name == "pz"
        assert obj.structure == {"stages": []}

    def test_pipeline_response(self):
        obj = CeciPipeline(id_=1, name="pz", description="Photo-z", structure={}, config={})
        assert obj.id_ == 1
        assert "id_" in CeciPipeline.col_names_for_table

    def test_variant_create(self):
        obj = CeciPipelineVariantCreate(
            name="gold", extra_description="Gold sample", overrides={}, ceci_pipeline_id=1
        )
        assert obj.ceci_pipeline_id == 1

    def test_variant_response(self):
        obj = CeciPipelineVariant(
            id_=2, name="gold", extra_description="", overrides={}, ceci_pipeline_id=1
        )
        assert obj.id_ == 2

    def test_instance_create(self):
        obj = CeciPipelineInstanceCreate(
            status=ExecutionStatus.SUCCESS,
            run_date=date(2025, 7, 20),
            ceci_pipeline_variant_id=1,
        )
        assert obj.status == ExecutionStatus.SUCCESS

    def test_instance_response(self):
        CeciPipelineInstance(
            uid_=uuid7(),
            status=ExecutionStatus.SUCCESS,
            run_date=date(2025, 7, 20),
            ceci_pipeline_variant_id=1,
        )
        assert "run_date" in CeciPipelineInstance.col_names_for_table


class TestCeciNodeTypes:
    def test_ceci_file_is_data(self):
        assert CeciNodeType.CECI_FILE.is_data
        assert not CeciNodeType.CECI_FILE.is_logic

    def test_ceci_stage_is_logic(self):
        assert CeciNodeType.CECI_STAGE_CALL.is_logic
        assert not CeciNodeType.CECI_STAGE_CALL.is_data

    def test_ceci_stage_call_create(self):
        obj = CeciStageCallCreate(
            name="FlexZBoostEstimator",
            python_path="rail.estimation.algos.flexzboost.FlexZBoostEstimator",
        )
        assert obj.node_type == "ceci_stage_call"
        assert obj.python_path == "rail.estimation.algos.flexzboost.FlexZBoostEstimator"

    def test_ceci_file_create(self):
        obj = CeciFileCreate(
            file_path="/tmp/output.hdf5",
            creator="ceci",
        )
        assert obj.node_type == "ceci_file"
        assert obj.file_path == "/tmp/output.hdf5"


# ---------------------------------------------------------------------------
# DB / layer tests
# ---------------------------------------------------------------------------


class TestCeciPipelineLayer:
    """Integration tests exercising the full layer stack for CECI pipeline tables."""

    def test_create_and_get_pipeline(self):
        from plombiere.local_sync import ceci_pipeline

        row = ceci_pipeline.create_row(
            name="pz_dp1", description="Photo-z pipeline", structure={"stages": []}, config={}
        )
        assert row.id_ is not None
        assert row.name == "pz_dp1"

        rows = ceci_pipeline.get_rows()
        assert any(r.name == "pz_dp1" for r in rows)

    def test_create_variant(self):
        from plombiere.local_sync import ceci_pipeline, ceci_pipeline_variant

        pipeline_row = ceci_pipeline.create_row(
            name="pz_v2", description="", structure={}, config={}
        )
        variant_row = ceci_pipeline_variant.create_row(
            name="gold",
            extra_description="Gold sample variant",
            overrides={"some_param": 1},
            ceci_pipeline_id=pipeline_row.id_,
        )
        assert variant_row.ceci_pipeline_id == pipeline_row.id_
        assert variant_row.name == "gold"

    def test_create_instance(self):
        from plombiere.local_sync import ceci_pipeline, ceci_pipeline_instance, ceci_pipeline_variant

        pipeline_row = ceci_pipeline.create_row(
            name="pz_v3", description="", structure={}, config={}
        )
        variant_row = ceci_pipeline_variant.create_row(
            name="silver", extra_description="", overrides={}, ceci_pipeline_id=pipeline_row.id_
        )
        instance_row = ceci_pipeline_instance.create_row(
            status=ExecutionStatus.SUCCESS.value,
            run_date=date(2025, 7, 20),
            ceci_pipeline_variant_id=variant_row.id_,
        )
        assert instance_row.uid_ is not None
        instances = ceci_pipeline_instance.get_rows()
        assert any(str(r.uid_) == str(instance_row.uid_) for r in instances)


# ---------------------------------------------------------------------------
# DOT pipeline registration tests
# ---------------------------------------------------------------------------

_PIPELINE_DOT = """\
digraph pz_pipeline {
    // File nodes
    input_catalog [type=input,  label="input_catalog", file_format="FITS"];
    model_file    [type=output, label="model_file",    file_format="pickle"];
    output_pz     [type=output, label="output_pz",     file_format="HDF5"];

    // Stage nodes
    inform   [type=stage, label="Inform",   python_path="rail.stages.Inform"];
    estimate [type=stage, label="Estimate", python_path="rail.stages.Estimate"];

    // Edges
    input_catalog -> inform   [arg_name="input"];
    inform        -> model_file;
    model_file    -> estimate [arg_name="model"];
    input_catalog -> estimate [arg_name="input"];
    estimate      -> output_pz;
}
"""


@pytest.fixture()
def dot_file(tmp_path: Path) -> Path:
    p = tmp_path / "pz_pipeline.dot"
    p.write_text(_PIPELINE_DOT)
    return p


class TestRegisterPipelineFromDot:
    def test_returns_pipeline(self, dot_file: Path):
        from plombiere.ceci_pipeline_dot import register_pipeline_from_dot

        pipeline, _, _ = register_pipeline_from_dot(dot_file, name="pz_pipeline")
        assert pipeline.name == "pz_pipeline"
        assert pipeline.id_ is not None

    def test_stage_count(self, dot_file: Path):
        from plombiere.ceci_pipeline_dot import register_pipeline_from_dot

        _, stages, _ = register_pipeline_from_dot(dot_file, name="pz_pipeline")
        assert len(stages) == 2

    def test_file_type_count(self, dot_file: Path):
        from plombiere.ceci_pipeline_dot import register_pipeline_from_dot

        _, _, file_types = register_pipeline_from_dot(dot_file, name="pz_pipeline")
        assert len(file_types) == 3

    def test_stage_names(self, dot_file: Path):
        from plombiere.ceci_pipeline_dot import register_pipeline_from_dot

        _, stages, _ = register_pipeline_from_dot(dot_file, name="pz_pipeline")
        names = {s.name for s in stages}
        assert names == {"Inform", "Estimate"}

    def test_stage_python_path(self, dot_file: Path):
        from plombiere.ceci_pipeline_dot import register_pipeline_from_dot

        _, stages, _ = register_pipeline_from_dot(dot_file, name="pz_pipeline")
        paths = {s.python_path for s in stages}
        assert "rail.stages.Inform" in paths
        assert "rail.stages.Estimate" in paths

    def test_file_type_formats(self, dot_file: Path):
        from plombiere.ceci_pipeline_dot import register_pipeline_from_dot

        _, _, file_types = register_pipeline_from_dot(dot_file, name="pz_pipeline")
        formats = {f.file_format for f in file_types}
        assert "FITS" in formats
        assert "HDF5" in formats

    def test_assoc_templates_created(self, dot_file: Path):
        from plombiere.ceci_pipeline_dot import register_pipeline_from_dot
        from tisserande.local_sync import assoc_template as assoc_ops

        pipeline, stages, file_types = register_pipeline_from_dot(dot_file, name="pz_pipeline")
        assocs = assoc_ops.get_rows()
        member_ids = {a.node_template_id for a in assocs if a.graph_template_id == pipeline.id_}
        expected_ids = {s.id_ for s in stages} | {f.id_ for f in file_types}
        assert member_ids == expected_ids

    def test_edge_templates_created(self, dot_file: Path):
        from plombiere.ceci_pipeline_dot import register_pipeline_from_dot
        from tisserande.local_sync import edge_template as et_ops

        register_pipeline_from_dot(dot_file, name="pz_pipeline")
        edges = et_ops.get_rows()
        assert len(edges) == 5

    def test_edge_arg_name(self, dot_file: Path):
        from plombiere.ceci_pipeline_dot import register_pipeline_from_dot
        from tisserande.local_sync import edge_template as et_ops

        _, stages, _ = register_pipeline_from_dot(dot_file, name="pz_pipeline")
        inform = next(s for s in stages if s.name == "Inform")
        edges = et_ops.get_rows()
        to_inform = [e for e in edges if e.to_id == inform.id_]
        assert any(e.arg_name == "input" for e in to_inform)

    def test_version_propagated(self, dot_file: Path):
        from plombiere.ceci_pipeline_dot import register_pipeline_from_dot

        pipeline, stages, file_types = register_pipeline_from_dot(
            dot_file, name="pz_pipeline", version="2.0"
        )
        assert pipeline.version == "2.0"
        assert all(s.version == "2.0" for s in stages)
        assert all(f.version == "2.0" for f in file_types)

    def test_pipeline_config_yaml_loads_stage_configs(self, dot_file: Path, tmp_path: Path):
        from plombiere.ceci_pipeline_dot import register_pipeline_from_dot

        config_data = {"Inform": {"n_jobs": 4}, "not_a_dict": "skip_me"}
        config_file = tmp_path / "config.yml"
        config_file.write_text(yaml.dump(config_data))
        _, stages, _ = register_pipeline_from_dot(
            dot_file, name="pz_pipeline", pipeline_config_yaml=config_file
        )
        inform = next(s for s in stages if s.name == "Inform")
        assert inform.default_config == {"n_jobs": 4}

    def test_pipeline_yaml_with_config_ref(self, dot_file: Path, tmp_path: Path):
        from plombiere.ceci_pipeline_dot import register_pipeline_from_dot

        config_data = {"Inform": {"n_jobs": 8}}
        config_file = tmp_path / "pipeline_config.yml"
        config_file.write_text(yaml.dump(config_data))
        pipeline_yaml_file = tmp_path / "pipeline.yaml"
        pipeline_yaml_file.write_text(yaml.dump({"config": "pipeline_config.yml"}))
        _, stages, _ = register_pipeline_from_dot(
            dot_file, name="pz_pipeline", pipeline_yaml=pipeline_yaml_file
        )
        inform = next(s for s in stages if s.name == "Inform")
        assert inform.default_config == {"n_jobs": 8}

    def test_pipeline_yaml_no_config_ref(self, dot_file: Path, tmp_path: Path):
        from plombiere.ceci_pipeline_dot import register_pipeline_from_dot

        pipeline_yaml_file = tmp_path / "pipeline.yaml"
        pipeline_yaml_file.write_text(yaml.dump({"stages": ["inform", "estimate"]}))
        _, stages, _ = register_pipeline_from_dot(
            dot_file, name="pz_pipeline", pipeline_yaml=pipeline_yaml_file
        )
        assert all(s.default_config is None for s in stages)

    def test_edge_label_used_as_arg_name(self, tmp_path: Path):
        from plombiere.ceci_pipeline_dot import register_pipeline_from_dot
        from tisserande.local_sync import edge_template as et_ops

        dot = """\
digraph {
    input_file [type=input, file_format="FITS"];
    my_stage [type=stage, python_path="rail.MyStage"];
    input_file -> my_stage [label="mylabel"];
}
"""
        p = tmp_path / "edgelabel.dot"
        p.write_text(dot)
        register_pipeline_from_dot(p, name="edgelabel")
        edges = et_ops.get_rows()
        assert any(e.arg_name == "mylabel" for e in edges)

    def test_empty_dot_raises(self, tmp_path: Path):
        from plombiere.ceci_pipeline_dot import register_pipeline_from_dot

        p = tmp_path / "empty.dot"
        p.write_text("")
        with pytest.raises(ValueError, match="No graph found"):
            register_pipeline_from_dot(p, name="empty")

    def test_node_without_type_raises(self, tmp_path: Path):
        from plombiere.ceci_pipeline_dot import register_pipeline_from_dot

        dot = """\
digraph {
    typeless_node [file_format="FITS"];
    my_stage [type=stage, python_path="rail.MyStage"];
    typeless_node -> my_stage;
}
"""
        p = tmp_path / "notype.dot"
        p.write_text(dot)
        with pytest.raises(ValueError, match="no 'type' attribute"):
            register_pipeline_from_dot(p, name="notype")

    def test_node_without_label_uses_node_name(self, tmp_path: Path):
        from plombiere.ceci_pipeline_dot import register_pipeline_from_dot

        dot = """\
digraph {
    input_file [type=input, file_format="FITS"];
    my_stage [type=stage, python_path="rail.MyStage"];
    input_file -> my_stage [arg_name="input"];
}
"""
        p = tmp_path / "nolabel.dot"
        p.write_text(dot)
        _, stages, file_types = register_pipeline_from_dot(p, name="nolabel")
        names = {s.name for s in stages} | {f.name for f in file_types}
        assert "my_stage" in names
        assert "input_file" in names

    def test_edge_with_unknown_node_skipped(self, tmp_path: Path):
        from plombiere.ceci_pipeline_dot import register_pipeline_from_dot
        from tisserande.local_sync import edge_template as et_ops

        dot = """\
digraph {
    input_file [type=input, file_format="FITS"];
    my_stage [type=stage, python_path="rail.MyStage"];
    input_file -> unknown_node [arg_name="bad"];
    input_file -> my_stage [arg_name="good"];
}
"""
        p = tmp_path / "unknown_edge.dot"
        p.write_text(dot)
        register_pipeline_from_dot(p, name="unknown_edge")
        edges = et_ops.get_rows()
        assert len(edges) == 1
        assert edges[0].arg_name == "good"

    def test_subgraph_nodes_and_edges_collected(self, tmp_path: Path):
        from plombiere.ceci_pipeline_dot import register_pipeline_from_dot
        from tisserande.local_sync import edge_template as et_ops

        # graph [rankdir=LR] makes pydot emit a "graph" pseudo-node, exercising
        # the _PSEUDO_NAMES deduplication guard inside _collect_nodes.
        dot = """\
digraph {
    graph [rankdir=LR];
    subgraph cluster_data {
        input_file [type=input, file_format="FITS"];
        inner_stage [type=stage, python_path="rail.Inner"];
        input_file -> inner_stage [arg_name="subg_input"];
    }
    outer_stage [type=stage, python_path="rail.Outer"];
    input_file -> outer_stage [arg_name="outer_input"];
}
"""
        p = tmp_path / "subgraph.dot"
        p.write_text(dot)
        _, stages, file_types = register_pipeline_from_dot(p, name="subgraph_pipeline")
        stage_names = {s.name for s in stages}
        assert "inner_stage" in stage_names
        assert "outer_stage" in stage_names
        assert len(file_types) >= 1
        edges = et_ops.get_rows()
        assert len(edges) >= 1
