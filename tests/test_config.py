import pytest

from deskreporter.config import ConfigError, load_config, parse_config


def test_built_in_example_loads(tmp_path):
    config = load_config(tmp_path / "missing.toml")
    assert config.source == "built-in example"
    assert [g.name for g in config.reporter.groups] == ["Issue", "Location"]
    assert config.reporter.data_columns() == ["Category", "Issue", "Location"]


def test_option_without_values_uses_group_name():
    config = parse_config({"reporter": {"groups": [{"name": "Area", "options": [{"label": "North"}]}]}})
    assert config.reporter.groups[0].options[0].values == {"Area": "North"}


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"reporter": {"groups": []}},
        {"reporter": {"groups": [{"name": "A", "options": []}]}},
        {"reporter": {"groups": [{"name": "A", "options": [{"label": "x"}, {"label": "x"}]}]}},
        {"reporter": {"groups": [{"name": "Timestamp", "options": [{"label": "x"}]}]}},
        {"reporter": {"groups": [{"name": "A", "options": [{"label": "x", "color": "brown"}]}]}},
        {"reporter": {"groups": [{"name": "A", "options": [{"label": "x"}]}]}, "viewer": {"error_types": []}},
    ],
)
def test_invalid_config_is_rejected(data):
    with pytest.raises(ConfigError):
        parse_config(data)


def test_user_config_file_is_used(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('[reporter]\ncolumns = 2\n[[reporter.groups]]\nname = "A"\noptions = [{ label = "x" }]\n',
                    encoding="utf-8")
    config = load_config(path)
    assert config.reporter.columns == 2
    assert config.source == str(path)


def test_data_file_constant_overrides_remembered_choice(tmp_path, monkeypatch):
    from deskreporter import settings

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    settings.save_data_file(tmp_path / "chosen.xlsx")
    assert settings.load_data_file() == tmp_path / "chosen.xlsx"

    monkeypatch.setattr(settings, "DATA_FILE", str(tmp_path / "fixed.xlsx"))
    assert settings.load_data_file() == tmp_path / "fixed.xlsx"


def test_button_colors_and_error_types():
    config = parse_config({
        "reporter": {"groups": [{"name": "A", "options": [{"label": "x", "color": "Teal"}, {"label": "y"}]}]},
        "viewer": {"error_types": ["Wrong place", " "]},
    })
    assert [o.color for o in config.reporter.groups[0].options] == ["teal", "slate"]
    assert config.viewer.error_types == ("Wrong place",)


def test_every_config_color_has_a_style():
    pytest.importorskip("tkinter")
    from deskreporter import theme
    from deskreporter.config import COLORS

    assert set(COLORS) == set(theme.TINTS)
