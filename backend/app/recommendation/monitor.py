"""Which monitor to put next to the PC when both must fit one budget."""
import re
from collections.abc import Iterable
from decimal import Decimal

from app.recommendation.optimizer import Option

LINES = {"1080p": (1920, 1080), "1440p": (2560, 1440), "4k": (3840, 2160)}
SMOOTH = {"gaming": 75, "competitive": 144}  # the least worth buying for the job, Hz
ENOUGH = 180     # beyond this a faster screen is paid for by a slower PC
SHARE = Decimal("0.16")


def choose(options: Iterable[Option], budget: Decimal, purpose: str, resolution: str,
           refresh: int | None = None) -> Option | None:
    """Every stated figure must fit: a monitor with an unknown resolution or refresh rate is never offered."""
    fit, least = [], refresh or SMOOTH.get(purpose, 60)
    for o in options:
        size = re.match(r"(\d+)×(\d+)$", str(o.get("resolution") or ""))
        if (size and (int(size[1]), int(size[2])) == LINES[resolution]
                and (o.get("refresh_rate") or 0) >= least and 21 <= (o.get("diagonal") or 0) <= 34):
            fit.append(o)
    affordable = [o for o in fit if o.price <= budget * SHARE]
    if purpose in SMOOTH and affordable and not refresh:  # a stated wish needs no guessing: the cheapest that meets it
        return min(affordable, key=lambda o: (-min(o.get("refresh_rate"), ENOUGH), o.price, o.part.id))
    return min(fit, key=lambda o: (o.price, o.part.id), default=None)
