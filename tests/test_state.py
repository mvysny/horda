import pytest

from horda.boxes import at
from horda.state import StateError, load, ports, save, save_ports


def test_remembers_the_boxes_in_order(tmp_path):
    path = tmp_path / "horda" / "state.json"
    assert load(path) == []
    save(path, [at("tower"), at("dev@attic")])
    assert load(path) == [at("tower"), at("dev@attic")]
    assert [file.name for file in path.parent.iterdir()] == ["state.json"]


def test_remembers_the_ports_and_the_boxes_apart(tmp_path):
    path = tmp_path / "state.json"
    assert ports(path) == {}
    save_ports(path, {"0-web": 20001})
    save(path, [at("tower")])
    save_ports(path, {"0-web": 20001, "0-phone@tower": 20002})
    assert load(path) == [at("tower")]
    assert ports(path) == {"0-web": 20001, "0-phone@tower": 20002}


def test_reads_the_first_version_which_had_no_ports(tmp_path):
    path = tmp_path / "state.json"
    path.write_text('{"boxes": ["tower"]}')
    assert (load(path), ports(path)) == ([at("tower")], {})


@pytest.mark.parametrize(
    "text",
    [
        "",
        "[]",
        "{}",
        '{"boxes": 3}',
        '{"boxes": [3]}',
        '{"boxes": [";"]}',
        '{"boxes": [], "ports": []}',
        '{"boxes": [], "ports": {"0-web": "20001"}}',
    ],
)
def test_says_which_file_is_broken(tmp_path, text):
    path = tmp_path / "state.json"
    path.write_text(text)
    with pytest.raises(StateError, match=r"Can't read .*state\.json"):
        load(path)
