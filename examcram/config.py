"""Config loading and defaults."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_config_dir

try:
    import tomllib  # py311+
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib


@dataclass
class APIConfig:
    provider: str = "anthropic"
    model: str = "claude-sonnet-4-5"


@dataclass
class LayoutConfig:
    columns: int = 6
    orientation: str = "landscape"
    font_size: float = 5.0
    code_style: str = "listings"


@dataclass
class CompilerConfig:
    backend: str = "tectonic"


@dataclass
class Config:
    api: APIConfig
    layout: LayoutConfig
    compiler: CompilerConfig


def default_config() -> Config:
    return Config(api=APIConfig(), layout=LayoutConfig(), compiler=CompilerConfig())


def config_path() -> Path:
    return Path(user_config_dir("examcram", "examcram")) / "config.toml"


def _workspace_fallback_path() -> Path:
    return Path.cwd() / ".examcram" / "config.toml"


def ensure_default_config() -> Path:
    path = config_path()
    try_paths = [path, _workspace_fallback_path()]
    chosen: Path | None = None
    for candidate in try_paths:
        try:
            if candidate.exists():
                return candidate
            candidate.parent.mkdir(parents=True, exist_ok=True)
            chosen = candidate
            break
        except PermissionError:
            continue

    if chosen is None:
        raise PermissionError("Unable to create config directory in default or workspace path")

    chosen.write_text(
        """[api]
provider = "anthropic"
model = "claude-sonnet-4-5"

[layout]
columns = 6
orientation = "landscape"
font_size = 5
code_style = "listings"

[compiler]
backend = "tectonic"
""",
        encoding="utf-8",
    )
    return chosen


def load_config() -> Config:
    path = ensure_default_config()
    data = tomllib.loads(path.read_text(encoding="utf-8"))

    api = data.get("api", {})
    layout = data.get("layout", {})
    compiler = data.get("compiler", {})

    return Config(
        api=APIConfig(
            provider=str(api.get("provider", "anthropic")),
            model=str(api.get("model", "claude-sonnet-4-5")),
        ),
        layout=LayoutConfig(
            columns=int(layout.get("columns", 6)),
            orientation=str(layout.get("orientation", "landscape")),
            font_size=float(layout.get("font_size", 5)),
            code_style=str(layout.get("code_style", "listings")),
        ),
        compiler=CompilerConfig(backend=str(compiler.get("backend", "tectonic"))),
    )
