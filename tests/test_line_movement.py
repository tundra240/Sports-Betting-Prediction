from __future__ import annotations

from footquant.analytics.line_movement import moved_toward_selection


def test_shortened_price_moved_toward_the_selection() -> None:
    assert moved_toward_selection(open_price=2.5, close_price=2.2) is True


def test_lengthened_price_did_not_move_toward_the_selection() -> None:
    assert moved_toward_selection(open_price=2.2, close_price=2.5) is False


def test_unchanged_price_did_not_move_toward_the_selection() -> None:
    assert moved_toward_selection(open_price=2.2, close_price=2.2) is False
