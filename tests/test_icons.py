from importlib import resources

import pytest

ICONS = resources.files("deskreporter") / "icons"


@pytest.mark.parametrize("name", ["deskreporter", "reporter", "viewer", "statistics"])
def test_icons_are_packaged(name):
    assert (ICONS / f"{name}.ico").is_file()
    assert (ICONS / f"{name}.png").is_file()


@pytest.mark.parametrize("name", ["deskreporter-16.png", "deskreporter-32.png", "deskreporter-48.png", "check.png",
                                  *(f"header-{n}.png" for n in ("reporter", "viewer", "statistics", "error")),
                                  *(f"header-logo-{n}.png" for n in ("reporter", "viewer", "statistics", "error"))])
def test_window_and_header_images_are_packaged(name):
    assert (ICONS / name).is_file()
