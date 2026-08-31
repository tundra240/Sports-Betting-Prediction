"""Line movement analysis (P1-15): the archive carries both opening and
closing Pinnacle prices, so whether a price moved toward a selection
between the two is usable as a closing-line-value proxy before real
exchange-based CLV is available (Phase 3). Reported separately from
profit — it's a leading indicator of genuine edge, not a P&L number.
"""

from __future__ import annotations


def moved_toward_selection(open_price: float, close_price: float) -> bool:
    """True if the closing price implies a higher probability than the
    opening price did for this selection — i.e. the odds shortened
    between open and close, meaning the market moved toward agreeing
    with the pick.
    """
    return close_price < open_price
