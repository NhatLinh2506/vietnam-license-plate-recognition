"""Text ordering and conservative format checks for ALPR experiments."""

import re
from statistics import median

_FORMAT = re.compile(r"[0-9]{2}[A-Z]{1,2}[0-9]{4,6}")
_DIGIT_LOOKALIKES = str.maketrans("OISB", "0158")


def normalize_plate(text):
    """Use the same ASCII comparison form as the vehicle registry."""
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def assess_plate(text):
    """Flag atypical formats and suggest only unambiguous numeric repairs."""
    number = normalize_plate(text)
    if not number:
        return "unreadable", None

    if _FORMAT.fullmatch(number):
        return "read", None

    suggestions = set()
    for series_size in (1, 2):
        series_end = 2 + series_size
        prefix, series, suffix = number[:2], number[2:series_end], number[series_end:]
        if not re.fullmatch(r"[A-Z]{1,2}", series):
            continue
        suggestion = (
            prefix.translate(_DIGIT_LOOKALIKES)
            + series
            + suffix.translate(_DIGIT_LOOKALIKES)
        )
        if _FORMAT.fullmatch(suggestion):
            suggestions.add(suggestion)

    return "needs_review", next(iter(suggestions)) if len(suggestions) == 1 else None


def order_by_rows(fragments):
    """Order OCR polygons top-to-bottom, then left-to-right within a row."""
    if len(fragments) < 2:
        return list(fragments)

    # Use the text edges, not the relative positions of separate rows, to estimate tilt.
    slopes = []
    for polygon, _, _ in fragments:
        (left_x, left_y), (right_x, right_y) = polygon[:2]
        if right_x - left_x >= 5:
            slope = (right_y - left_y) / (right_x - left_x)
            if abs(slope) <= 0.35:
                slopes.append(slope)
    tilt = median(slopes) if slopes else 0

    positions = []
    for fragment in fragments:
        polygon = fragment[0]
        x = sum(point[0] for point in polygon) / len(polygon)
        projected = [point[1] - tilt * point[0] for point in polygon]
        y = sum(projected) / len(projected)
        positions.append((y, x, max(projected) - min(projected), fragment))

    tolerance = max(2, 0.45 * median(position[2] for position in positions))
    rows = []
    for position in sorted(positions, key=lambda item: item[0]):
        if not rows or position[0] - median(item[0] for item in rows[-1]) > tolerance:
            rows.append([])
        rows[-1].append(position)

    return [
        position[3]
        for row in rows
        for position in sorted(row, key=lambda item: item[1])
    ]


def text_confidence(fragments):
    """Character-count-weighted OCR score, separate from detector confidence."""
    weighted = [
        (len(normalize_plate(text)), float(score))
        for _, text, score in fragments
        if score is not None
    ]
    characters = sum(size for size, _ in weighted)
    if not characters:
        return None
    return sum(size * score for size, score in weighted) / characters
