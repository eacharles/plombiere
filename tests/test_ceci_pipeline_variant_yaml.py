"""Tests for register_pipeline_variant_from_yaml."""

from __future__ import annotations

import pytest
import yaml


@pytest.fixture()
def _pipeline():
    from plombiere.local_sync import ceci_pipeline
    return ceci_pipeline.create_row(
        name="pz_pipeline", description="", structure={}, config={}
    )


@pytest.fixture()
def overrides_yaml(tmp_path):
    data = {
        "stage_a": {"param1": 10},
        "stage_b": {"lr": 0.01},
        "not_a_stage": "skip_me",
    }
    p = tmp_path / "overrides.yml"
    p.write_text(yaml.dump(data))
    return p


class TestRegisterPipelineVariantFromYaml:
    def test_creates_variant(self, _pipeline, overrides_yaml):
        from plombiere.ceci_pipeline_variant_yaml import register_pipeline_variant_from_yaml

        variant = register_pipeline_variant_from_yaml(
            pipeline_name="pz_pipeline",
            overrides_yaml=overrides_yaml,
            variant_name="v1",
        )
        assert variant.name == "v1"
        assert variant.ceci_pipeline_id == _pipeline.id_

    def test_overrides_stored(self, _pipeline, overrides_yaml):
        from plombiere.ceci_pipeline_variant_yaml import register_pipeline_variant_from_yaml

        variant = register_pipeline_variant_from_yaml(
            pipeline_name="pz_pipeline",
            overrides_yaml=overrides_yaml,
            variant_name="v1",
        )
        assert "stage_a" in variant.overrides
        assert variant.overrides["stage_a"]["param1"] == 10
        assert "stage_b" in variant.overrides

    def test_non_dict_values_filtered(self, _pipeline, overrides_yaml):
        from plombiere.ceci_pipeline_variant_yaml import register_pipeline_variant_from_yaml

        variant = register_pipeline_variant_from_yaml(
            pipeline_name="pz_pipeline",
            overrides_yaml=overrides_yaml,
            variant_name="v1",
        )
        assert "not_a_stage" not in variant.overrides

    def test_raises_for_unknown_pipeline(self, overrides_yaml):
        from plombiere.ceci_pipeline_variant_yaml import register_pipeline_variant_from_yaml

        with pytest.raises(ValueError, match="No CeciPipeline named"):
            register_pipeline_variant_from_yaml(
                pipeline_name="nonexistent",
                overrides_yaml=overrides_yaml,
                variant_name="v1",
            )

    def test_version_stored(self, _pipeline, overrides_yaml):
        from plombiere.ceci_pipeline_variant_yaml import register_pipeline_variant_from_yaml

        variant = register_pipeline_variant_from_yaml(
            pipeline_name="pz_pipeline",
            overrides_yaml=overrides_yaml,
            variant_name="v1",
            version="2.5",
        )
        assert variant.version == "2.5"

    def test_description_stored(self, _pipeline, overrides_yaml):
        from plombiere.ceci_pipeline_variant_yaml import register_pipeline_variant_from_yaml

        variant = register_pipeline_variant_from_yaml(
            pipeline_name="pz_pipeline",
            overrides_yaml=overrides_yaml,
            variant_name="v1",
            description="Gold sample",
        )
        assert variant.description == "Gold sample"

    def test_empty_overrides_yaml(self, _pipeline, tmp_path):
        from plombiere.ceci_pipeline_variant_yaml import register_pipeline_variant_from_yaml

        p = tmp_path / "empty.yml"
        p.write_text("")
        variant = register_pipeline_variant_from_yaml(
            pipeline_name="pz_pipeline",
            overrides_yaml=p,
            variant_name="v1",
        )
        assert variant.overrides == {}
