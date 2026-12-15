from uuid import UUID

from horda.boxes import LOCAL, VM, State, at
from horda.folders import Folder, Listing
from horda.recent import MOST, forgotten, opened, shown

WEB = VM(LOCAL, str(UUID(int=1)), "web", State.RUNNING)
PHONE = VM(at("tower"), str(UUID(int=2)), "phone", State.OFF)


def test_the_folder_opened_last_comes_first_and_only_once():
    recent = opened([], Folder(WEB, "work/shop"))
    recent = opened(recent, Folder(PHONE, "work/app"))
    recent = opened(recent, Folder(WEB, "work/shop"))
    assert recent == [(WEB.id, "work/shop"), (PHONE.id, "work/app")]


def test_a_forgotten_folder_is_gone_and_the_others_stay_as_they_were():
    recent = [(WEB.id, "work/shop"), (PHONE.id, "work/app"), (WEB.id, "work/api")]
    assert forgotten(recent, Folder(PHONE, "work/app")) == [
        (WEB.id, "work/shop"),
        (WEB.id, "work/api"),
    ]
    # The same path in another VM is another folder.
    assert forgotten(recent, Folder(WEB, "work/app")) == recent


def test_keeps_no_more_than_the_most():
    recent: list[tuple[str, str]] = []
    for i in range(MOST + 1):
        recent = opened(recent, Folder(WEB, f"work/{i}"))
    assert len(recent) == MOST
    assert recent[0] == (WEB.id, f"work/{MOST}")
    assert (WEB.id, "work/0") not in recent


def test_shows_those_that_can_be_opened():
    recent = [
        (WEB.id, "work/shop"),
        (PHONE.id, "work/app"),  # off, so there is no listing to tell
        (WEB.id, "work/gone"),
        (WEB.id, "work/sho"),  # the start of another one
        (str(UUID(int=3)), "work/old"),  # a VM that no box reports
        (WEB.id, "work"),  # the first in the listing
        (WEB.id, "work/api/v2"),  # inside a project, so not listed
        (WEB.id, "work/apis/v2"),  # inside a folder that starts as a project does
        (WEB.id, "work/api"),
    ]
    listings = {WEB: Listing(projects=b"work/api\0", others=b"work\0work/shop\0work/shopping\0")}
    assert shown(recent, [WEB, PHONE], listings) == [
        Folder(WEB, "work/shop"),
        Folder(PHONE, "work/app"),
        Folder(WEB, "work"),
        Folder(WEB, "work/api/v2"),
        Folder(WEB, "work/api"),
    ]


def test_shows_the_folders_of_a_running_vm_before_it_listed_them():
    assert shown([(WEB.id, "work/shop")], [WEB], {}) == [Folder(WEB, "work/shop")]
