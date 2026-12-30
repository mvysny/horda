import pytest

from horda.ui.cpu_meter import CpuMeter


def bars(meter: CpuMeter) -> tuple[float, float]:
    """How far the solid bar and the pale one go, 0 to 1, as they are painted."""
    picture = meter.grab().toImage()
    # Under the text, where there is only a bar or none.
    y = picture.height() - round(4 * picture.devicePixelRatio())
    colours = [picture.pixelColor(x, y).name() for x in range(4, picture.width() - 4)]
    empty = CpuMeter()
    empty.resize(meter.size())
    nothing = empty.grab().toImage().pixelColor(picture.width() // 2, y).name()
    full = CpuMeter()
    full.resize(meter.size())
    full.show_use(1.0, 1000)
    pale = full.grab().toImage().pixelColor(picture.width() // 2, y).name()
    assert pale != nothing
    neither = [colour for colour in colours if colour not in (pale, nothing)]
    filled = [colour for colour in colours if colour != nothing]
    return len(neither) / len(colours), len(filled) / len(colours)


@pytest.mark.parametrize(
    ("used", "cores", "solid", "pale", "said"),
    [
        (0.0, 24, 0.0, 0.0, "CPU 0.0 of 24 cores"),
        (0.24, 24, 0.01, 0.24, "CPU 0.2 of 24 cores"),
        (1.0, 24, 1 / 24, 1.0, "CPU 1.0 of 24 cores"),
        (6.5, 24, 6.5 / 24, 1.0, "CPU 6.5 of 24 cores"),
        (24.0, 24, 1.0, 1.0, "CPU 24.0 of 24 cores"),
        (0.5, 1, 0.5, 0.5, "CPU 0.5 of 1 core"),
    ],
)
def test_the_pale_bar_is_full_at_one_core(used, cores, solid, pale, said):
    meter = CpuMeter()
    meter.resize(400, 24)
    meter.show_use(used, cores)
    assert meter.text() == said
    assert bars(meter) == (pytest.approx(solid, abs=0.03), pytest.approx(pale, abs=0.03))


def test_a_host_that_is_gone_leaves_no_bar():
    meter = CpuMeter()
    meter.resize(400, 24)
    meter.show_use(6.5, 24)
    meter.clear()
    assert (meter.text(), bars(meter)) == ("CPU", (0.0, 0.0))
