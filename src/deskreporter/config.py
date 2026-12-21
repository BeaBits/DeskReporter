"""Load and validate the DeskReporter configuration (TOML)."""

import tomllib
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from deskreporter.settings import config_dir


class ConfigError(Exception):
    """Raised when the configuration file is missing required content."""


# Button colours available in the configuration (see theme.TINTS).
COLORS = ("blue", "amber", "green", "violet", "teal", "rose", "slate")
DEFAULT_ERROR_TYPES = ("Wrong category", "Wrong location", "Wrong time", "Duplicate entry", "Other")


@dataclass(frozen=True)
class Option:
    label: str
    values: dict[str, str]
    color: str = "slate"


@dataclass(frozen=True)
class Group:
    name: str
    options: tuple[Option, ...]


@dataclass(frozen=True)
class ReporterConfig:
    columns: int
    groups: tuple[Group, ...]

    def data_columns(self) -> list[str]:
        """Columns written by the reporter, in first-seen order."""
        names: list[str] = []
        for group in self.groups:
            for option in group.options:
                for key in option.values:
                    if key not in names:
                        names.append(key)
        return names


@dataclass(frozen=True)
class ViewerConfig:
    refresh_seconds: int = 5
    error_types: tuple[str, ...] = DEFAULT_ERROR_TYPES


@dataclass(frozen=True)
class Config:
    reporter: ReporterConfig
    viewer: ViewerConfig = field(default_factory=ViewerConfig)
    source: str = "built-in example"


def user_config_file() -> Path:
    return config_dir() / "config.toml"


def load_config(path: Path | None = None) -> Config:
    """Load the user's config.toml, or the built-in example if there is none."""
    path = path or user_config_file()
    if path.exists():
        try:
            data = tomllib.loads(path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as exc:
            raise ConfigError(f"Could not read {path}: {exc}") from exc
        return parse_config(data, source=str(path))
    text = resources.files("deskreporter").joinpath("default_config.toml").read_text(encoding="utf-8")
    return parse_config(tomllib.loads(text))


def parse_config(data: dict, source: str = "built-in example") -> Config:
    reporter = data.get("reporter")
    if not isinstance(reporter, dict):
        raise ConfigError("The [reporter] section is missing.")

    groups = []
    for index, raw_group in enumerate(reporter.get("groups") or [], start=1):
        name = str(raw_group.get("name") or "").strip()
        if not name:
            raise ConfigError(f"Group {index} has no name.")
        options = []
        for raw_option in raw_group.get("options") or []:
            label = str(raw_option.get("label") or "").strip()
            if not label:
                raise ConfigError(f"An option in group '{name}' has no label.")
            values = raw_option.get("values") or {name: label}
            color = str(raw_option.get("color") or "slate").strip().lower()
            if color not in COLORS:
                raise ConfigError(f"Unknown color '{color}' for '{label}'. Use one of: {', '.join(COLORS)}.")
            options.append(Option(label, {str(k): str(v) for k, v in values.items()}, color))
        if not options:
            raise ConfigError(f"Group '{name}' has no options.")
        groups.append(Group(name, tuple(options)))
    if not groups:
        raise ConfigError("No [[reporter.groups]] are defined.")

    labels = [option.label for group in groups for option in group.options]
    if len(labels) != len(set(labels)):
        raise ConfigError("Button labels must be unique.")

    reserved = {"Timestamp", "Entry ID"}
    columns = ReporterConfig(1, tuple(groups)).data_columns()
    if reserved & set(columns):
        raise ConfigError("'Timestamp' and 'Entry ID' are reserved column names.")

    viewer = data.get("viewer") or {}
    error_types = tuple(str(t).strip() for t in viewer.get("error_types", DEFAULT_ERROR_TYPES) if str(t).strip())
    if not error_types:
        raise ConfigError("[viewer] error_types must contain at least one type.")
    return Config(
        reporter=ReporterConfig(
            columns=max(1, int(reporter.get("columns", 3))),
            groups=tuple(groups),
        ),
        viewer=ViewerConfig(
            refresh_seconds=max(1, int(viewer.get("refresh_seconds", 5))),
            error_types=error_types,
        ),
        source=source,
    )
