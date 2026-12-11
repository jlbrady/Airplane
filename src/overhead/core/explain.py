"""Plain-words explanation for an empty result, built from the diagnostics."""

from __future__ import annotations

from overhead.core.models import Diagnostics


def _planes(n: int) -> str:
    return "1 plane" if n == 1 else f"{n} planes"


def explain_empty(d: Diagnostics) -> str:
    """Why nothing matched, and what to try. Assumes ``d.shown == 0``."""
    if d.total == 0:
        return "No planes nearby right now. Try a larger radius, or check back in a minute."
    if d.in_range == 0:
        if d.too_far:
            return (
                f"{_planes(d.too_far)} in the area, but none within your radius. "
                "Try a larger radius."
            )
        if d.on_ground:
            return f"{_planes(d.on_ground)} nearby, but all on the ground."
        return "No recent positions nearby. Check back in a minute."
    if d.outside_view and not d.below_horizon:
        lead = "but all" if d.in_range > 1 else "but it is"
        return (
            f"{_planes(d.in_range)} nearby, {lead} outside your view. "
            "Try widening the field of view or turning the dial."
        )
    if d.below_horizon and not d.outside_view:
        return f"{_planes(d.in_range)} nearby, but too low to see over the horizon."
    return (
        f"{_planes(d.in_range)} nearby, but none in your view. "
        "Try widening the field of view or turning the dial."
    )
