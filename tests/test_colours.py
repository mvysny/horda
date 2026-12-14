from uuid import UUID

from horda.boxes import LOCAL, VM, State, at
from horda.colours import PALETTE, Colours, fresh

WEB = VM(LOCAL, str(UUID(int=1)), "web", State.RUNNING)
PHONE = VM(at("tower"), str(UUID(int=2)), "phone", State.OFF)


def test_a_fresh_colour_is_one_that_the_fewest_vms_have():
    assert fresh([]) == PALETTE[0]
    assert fresh([PALETTE[0], None, "#123456"]) == PALETTE[1]
    assert fresh([*PALETTE, PALETTE[0], PALETTE[1]]) == PALETTE[2]
    assert fresh([], instead_of=PALETTE[0]) == PALETTE[1]


def test_a_vm_seen_for_the_first_time_gets_a_fresh_colour_and_keeps_it(tmp_path):
    path = tmp_path / "state.json"
    changed: list[VM] = []
    colours = Colours(path, changed.append)
    for vm in (WEB, PHONE, WEB):
        colours.give(vm)
    assert (colours.of(WEB), colours.of(PHONE)) == PALETTE[:2]
    assert changed == [WEB, PHONE]
    assert Colours(path, changed.append).of(PHONE) == PALETTE[1]


def test_a_vm_whose_colour_was_taken_away_gets_none_again(tmp_path):
    path = tmp_path / "state.json"
    colours = Colours(path, lambda vm: None)
    colours.give(WEB)
    colours.set(WEB, None)
    again = Colours(path, lambda vm: None)
    again.give(WEB)
    assert again.of(WEB) is None


def test_another_colour_is_neither_its_own_nor_that_of_another_vm(tmp_path):
    colours = Colours(tmp_path / "state.json", lambda vm: None)
    colours.give(WEB)
    colours.give(PHONE)
    assert colours.another(WEB) == PALETTE[2]
    colours.set(PHONE, None)
    assert colours.another(WEB) == PALETTE[1]
