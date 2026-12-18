from dataclasses import dataclass


@dataclass(frozen=True)
class OrderTotals:
    subtotal_cents: int
    discount_cents: int
    total_cents: int


def compute_totals(
    line_items: list[tuple[int, int]], percent_off: int = 0
) -> OrderTotals:
    """Compute order totals in integer cents from (quantity, unit_price_cents) pairs.

    The discount is a percentage of the whole-order subtotal, rounded half up.
    """
    subtotal_cents = sum(quantity * unit_price_cents for quantity, unit_price_cents in line_items)
    discount_cents = (subtotal_cents * percent_off + 50) // 100
    total_cents = subtotal_cents - discount_cents
    return OrderTotals(
        subtotal_cents=subtotal_cents,
        discount_cents=discount_cents,
        total_cents=total_cents,
    )
