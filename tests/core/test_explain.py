import pytest

from overhead.core.explain import explain_empty
from overhead.core.models import Diagnostics


@pytest.mark.parametrize(
    ("diagnostics", "expected"),
    [
        (
            Diagnostics(),
            "No planes nearby right now. Try a larger radius, or check back in a minute.",
        ),
        (
            Diagnostics(total=8, outside_view=8),
            "8 planes nearby, but all outside your view. "
            "Try widening the field of view or turning the dial.",
        ),
        (
            Diagnostics(total=1, outside_view=1),
            "1 plane nearby, but it is outside your view. "
            "Try widening the field of view or turning the dial.",
        ),
        (
            Diagnostics(total=5, too_far=4, on_ground=1),
            "4 planes in the area, but none within your radius. Try a larger radius.",
        ),
        (Diagnostics(total=3, on_ground=3), "3 planes nearby, but all on the ground."),
        (Diagnostics(total=2, stale=2), "No recent positions nearby. Check back in a minute."),
        (
            Diagnostics(total=2, below_horizon=2),
            "2 planes nearby, but too low to see over the horizon.",
        ),
        (
            Diagnostics(total=4, outside_view=3, below_horizon=1),
            "4 planes nearby, but none in your view. "
            "Try widening the field of view or turning the dial.",
        ),
    ],
)
def test_explain_empty(diagnostics: Diagnostics, expected: str) -> None:
    assert diagnostics.shown == 0
    assert explain_empty(diagnostics) == expected
