"""Automatic price calculation in Saudi riyals (SAR).

Each hour is charged at the court's off-peak or peak rate depending on the
hour in which it starts. Amounts are integers, so no rounding is required.
"""

from . import config


def is_peak(hour):
    return hour >= config.PEAK_START_HOUR


def calculate_price(offpeak_rate, peak_rate, start_hour, duration):
    """Return the total price and an hour-by-hour breakdown."""
    if duration < config.MIN_DURATION or duration > config.MAX_DURATION:
        raise ValueError("duration out of range")
    if start_hour < config.OPEN_HOUR or start_hour + duration > config.CLOSE_HOUR:
        raise ValueError("reservation outside opening hours")
    lines = []
    for hour in range(start_hour, start_hour + duration):
        rate = peak_rate if is_peak(hour) else offpeak_rate
        lines.append({"hour": hour, "rate": rate, "peak": is_peak(hour)})
    total = sum(line["rate"] for line in lines)
    return total, lines


def format_sar(amount):
    """Format an integer amount, e.g. 1250 -> 'SAR 1,250'."""
    return f"{config.CURRENCY} {amount:,}"
