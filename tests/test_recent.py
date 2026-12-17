from uuid import UUID

from horda.boxes import LOCAL, VM, State, at
from horda.folders import Folder, Listing
from horda.recent import MOST, Opened, forgotten, opened, shown

WEB = VM(LOCAL, str(UUID(int=1)), "web", State.RUNNING)
PHONE = VM(at("tower"), str(UUID(int=2)), "phone", State.OFF)


def keys(recent: list[Opened]) -> list[tuple[str, str]]:
    return [each.key for each in recent]


def test_the_folder_opened_last_comes_first_and_only_once():
    recent = opened([], Folder(WEB, "work/shop"))
    recent = opened(recent, Folder(PHONE, "work/app"))
    recent = opened(recent, Folder(WEB, "work/shop"))
    assert keys(recent) == [(WEB.id, "work/shop"), (PHONE.id, "work/app")]


def test_a_forgotten_folder_is_gone_and_the_others_stay_as_they_were():
    recent = [Opened(WEB.id, "work/shop"), Opened(PHONE.id, "work/app"), Opened(WEB.id, "work/api")]
    assert keys(forgotten(recent, Folder(PHONE, "work/app"))) == [
        (WEB.id, "work/shop"),
        (WEB.id, "work/api"),
    ]
    # The same path in another VM is another folder.
    assert forgotten(recent, Folder(WEB, "work/app")) == recent


def test_keeps_no_more_than_the_most():
    recent: list[Opened] = []
    for i in range(MOST + 1):
        recent = opened(recent, Folder(WEB, f"work/{i}"))
    assert len(recent) == MOST
    assert recent[0].key == (WEB.id, f"work/{MOST}")
    assert (WEB.id, "work/0") not in keys(recent)


def test_shows_those_that_can_be_opened():
    recent = [
        Opened(WEB.id, "work/shop"),
        Opened(PHONE.id, "work/app"),  # off, so there is no listing to tell
        Opened(WEB.id, "work/gone"),
        Opened(WEB.id, "work/sho"),  # the start of another one
        Opened(str(UUID(int=3)), "work/old"),  # a VM that no box reports
        Opened(WEB.id, "work"),  # the first in the listing
        Opened(WEB.id, "work/api/v2"),  # inside a project, so not listed
        Opened(WEB.id, "work/apis/v2"),  # inside a folder that starts as a project does
        Opened(WEB.id, "work/api"),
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
    assert shown([Opened(WEB.id, "work/shop")], [WEB], {}) == [Folder(WEB, "work/shop")]
