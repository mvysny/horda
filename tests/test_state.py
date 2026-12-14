import pytest

from horda.boxes import at
from horda.state import StateError, load, save


def test_remembers_the_boxes_in_order(tmp_path):
    path = tmp_path / "horda" / "state.json"
    assert load(path) == []
    save(path, [at("tower"), at("dev@attic")])
    assert load(path) == [at("tower"), at("dev@attic")]
    assert [file.name for file in path.parent.iterdir()] == ["state.json"]


@pytest.mark.parametrize(
    "text", ["", "[]", "{}", '{"boxes": 3}', '{"boxes": [3]}', '{"boxes": [";"]}']
)
def test_says_which_file_is_broken(tmp_path, text):
    path = tmp_path / "state.json"
    path.write_text(text)
    with pytest.raises(StateError, match=r"Can't read .*state\.json"):
        load(path)
