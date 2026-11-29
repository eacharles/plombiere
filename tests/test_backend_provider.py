"""Tests for BackendProvider singleton and _TypeFilteredNodeOps."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest


@pytest.fixture(autouse=True)
def _reset_backend():
    from plombiere.backend.provider import BackendProvider
    BackendProvider.reset()
    yield
    BackendProvider.reset()


class TestTypeFilteredNodeOps:
    def test_get_rows_filters_by_type(self):
        from plombiere.backend.provider import _TypeFilteredNodeOps

        mock_ops = MagicMock()
        mock_ops.get_rows.return_value = [
            MagicMock(node_type="ceci_file"),
            MagicMock(node_type="ceci_stage_call"),
            MagicMock(node_type="ceci_file"),
        ]
        filtered = _TypeFilteredNodeOps(mock_ops, "ceci_file")
        result = filtered.get_rows()
        assert len(result) == 2
        assert all(str(r.node_type) == "ceci_file" for r in result)

    def test_get_rows_empty_when_no_match(self):
        from plombiere.backend.provider import _TypeFilteredNodeOps

        mock_ops = MagicMock()
        mock_ops.get_rows.return_value = [MagicMock(node_type="ceci_stage_call")]
        filtered = _TypeFilteredNodeOps(mock_ops, "ceci_file")
        assert filtered.get_rows() == []

    def test_count_rows(self):
        from plombiere.backend.provider import _TypeFilteredNodeOps

        mock_ops = MagicMock()
        mock_ops.get_rows.return_value = [
            MagicMock(node_type="ceci_file"),
            MagicMock(node_type="ceci_stage_call"),
        ]
        filtered = _TypeFilteredNodeOps(mock_ops, "ceci_file")
        assert filtered.count_rows() == 1

    def test_get_row_passes_through(self):
        from plombiere.backend.provider import _TypeFilteredNodeOps

        mock_ops = MagicMock()
        filtered = _TypeFilteredNodeOps(mock_ops, "ceci_file")
        filtered.get_row("some-id")
        mock_ops.get_row.assert_called_once_with("some-id")

    def test_delete_row_passes_through(self):
        from plombiere.backend.provider import _TypeFilteredNodeOps

        mock_ops = MagicMock()
        filtered = _TypeFilteredNodeOps(mock_ops, "ceci_file")
        filtered.delete_row("some-id")
        mock_ops.delete_row.assert_called_once_with("some-id")


class TestBackendSettings:
    def test_default_db_url(self):
        from plombiere.backend.provider import BackendSettings

        s = BackendSettings()
        assert "sqlite" in s.db_url
        assert s.db_url.endswith(".db")

    def test_custom_db_url(self):
        from plombiere.backend.provider import BackendSettings

        s = BackendSettings(db_url="sqlite+aiosqlite://")
        assert s.db_url == "sqlite+aiosqlite://"


class TestBackendProvider:
    def test_get_returns_instance(self):
        from plombiere.backend.provider import BackendProvider

        p = BackendProvider.get()
        assert p is not None

    def test_get_returns_singleton(self):
        from plombiere.backend.provider import BackendProvider

        p1 = BackendProvider.get()
        p2 = BackendProvider.get()
        assert p1 is p2

    def test_reset_clears_singleton(self):
        from plombiere.backend.provider import BackendProvider

        p1 = BackendProvider.get()
        BackendProvider.reset()
        p2 = BackendProvider.get()
        assert p1 is not p2

    def test_settings_property(self):
        from plombiere.backend.provider import BackendProvider, BackendSettings

        p = BackendProvider.get()
        assert isinstance(p.settings, BackendSettings)

    def test_configure_updates_settings(self):
        from plombiere.backend.provider import BackendProvider, BackendSettings

        p = BackendProvider.get()
        new_settings = BackendSettings(db_url="sqlite+aiosqlite://")
        p.configure(new_settings)
        assert p.settings.db_url == "sqlite+aiosqlite://"

    def test_configure_clears_initialized_flag(self):
        from plombiere.backend.provider import BackendProvider, BackendSettings

        p = BackendProvider.get()
        p._initialized = True
        p.configure(BackendSettings(db_url="sqlite+aiosqlite://"))
        assert not p._initialized

    def test_initialize_sets_flag(self):
        from plombiere.backend.provider import BackendProvider, BackendSettings

        p = BackendProvider.get()
        p.configure(BackendSettings(db_url="sqlite+aiosqlite://"))
        p.initialize()
        assert p._initialized

    def test_get_ops_returns_non_none(self):
        from plombiere.backend.provider import BackendProvider, BackendSettings

        p = BackendProvider.get()
        p.configure(BackendSettings(db_url="sqlite+aiosqlite://"))
        for name in [
            "node", "edge", "association",
            "ceci_file", "ceci_stage_call",
            "ceci_pipeline", "ceci_pipeline_variant", "ceci_pipeline_instance",
        ]:
            ops = p.get_ops(name)
            assert ops is not None, f"get_ops({name!r}) returned None"

    def test_get_ops_ceci_file_is_filtered(self):
        from plombiere.backend.provider import BackendProvider, BackendSettings, _TypeFilteredNodeOps

        p = BackendProvider.get()
        p.configure(BackendSettings(db_url="sqlite+aiosqlite://"))
        ops = p.get_ops("ceci_file")
        assert isinstance(ops, _TypeFilteredNodeOps)

    def test_get_ops_ceci_stage_call_is_filtered(self):
        from plombiere.backend.provider import BackendProvider, BackendSettings, _TypeFilteredNodeOps

        p = BackendProvider.get()
        p.configure(BackendSettings(db_url="sqlite+aiosqlite://"))
        ops = p.get_ops("ceci_stage_call")
        assert isinstance(ops, _TypeFilteredNodeOps)

    def test_get_ops_unknown_raises_key_error(self):
        from plombiere.backend.provider import BackendProvider, BackendSettings

        p = BackendProvider.get()
        p.configure(BackendSettings(db_url="sqlite+aiosqlite://"))
        with pytest.raises(KeyError):
            p.get_ops("nonexistent_entity")

    def test_ensure_initialized_calls_initialize(self):
        from plombiere.backend.provider import BackendProvider, BackendSettings

        p = BackendProvider.get()
        p.configure(BackendSettings(db_url="sqlite+aiosqlite://"))
        assert not p._initialized
        p._ensure_initialized()
        assert p._initialized
