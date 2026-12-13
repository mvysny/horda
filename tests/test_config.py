from pathlib import Path

import pytest

from horda.config import VM, ConfigError, load


def written(folder: Path, text: str) -> Path:
    path = folder / "config.toml"
    path.write_text(text)
    return path


def test_reads_the_vms_in_order(tmp_path):
    path = written(tmp_path, '[[vm]]\nname = "web"\nssh = "dev@web-vm"\n[[vm]]\nname = "phone"\n')
    assert load(path) == [VM("web", "dev@web-vm"), VM("phone", "phone")]


def test_says_which_file_is_missing(tmp_path):
    with pytest.raises(ConfigError, match=r"no .*config\.toml yet"):
        load(tmp_path / "config.toml")


@pytest.mark.parametrize(
    ("text", "complaint"),
    [
        ("", "lists no VMs"),
        ("vm = 3", "lists no VMs"),
        ("[[vm]", "Can't read"),
        ('[[vm]]\nssh = "web"', "without a name"),
        ('[[vm]]\nname = "web"\nssh = 5', "has to be a text"),
    ],
)
def test_explains_a_broken_config(tmp_path, text, complaint):
    with pytest.raises(ConfigError, match=complaint):
        load(written(tmp_path, text))
