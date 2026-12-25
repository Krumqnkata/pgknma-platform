"""A simple map of Bulgaria for „Откъде са“. Drawn from a short list of points on the border,
so nothing is loaded from other sites."""

from .visit_places import CITIES

# Longitude and latitude along the border, clockwise from the mouth of the Timok.
_BORDER = (
    (22.67, 44.21), (22.99, 44.10), (23.03, 44.02), (22.87, 43.96), (22.92, 43.83), (23.24, 43.84), (23.62, 43.80), (23.96, 43.75),
    (24.40, 43.70), (24.90, 43.72), (25.30, 43.63), (25.60, 43.65), (25.88, 43.77), (26.05, 43.94), (26.45, 44.03), (27.00, 44.14),
    (27.27, 44.13), (27.42, 44.02), (27.68, 43.97), (27.96, 43.84), (28.22, 43.76), (28.58, 43.74), (28.56, 43.45), (28.46, 43.37),
    (28.16, 43.40), (28.01, 43.23), (27.92, 43.19), (27.91, 42.98), (27.88, 42.84), (27.90, 42.70), (27.73, 42.68), (27.63, 42.56),
    (27.47, 42.51), (27.48, 42.45), (27.65, 42.42), (27.72, 42.38), (27.77, 42.26), (27.86, 42.18), (27.98, 42.06), (28.02, 41.98),
    (27.82, 41.95), (27.55, 41.91), (27.30, 42.09), (27.02, 42.06), (26.60, 41.97), (26.55, 41.84), (26.36, 41.71), (26.07, 41.70),
    (26.13, 41.36), (25.92, 41.31), (25.55, 41.32), (25.28, 41.24), (24.94, 41.40), (24.80, 41.34), (24.55, 41.57), (24.18, 41.52),
    (24.06, 41.46), (23.67, 41.42), (23.33, 41.37), (22.95, 41.34), (22.94, 41.63), (23.03, 41.76), (22.86, 41.88), (22.85, 42.02),
    (22.51, 42.15), (22.36, 42.32), (22.47, 42.40), (22.55, 42.48), (22.43, 42.57), (22.50, 42.74), (22.44, 42.82), (22.74, 42.89),
    (22.99, 43.14), (22.99, 43.19), (22.76, 43.38), (22.53, 43.47), (22.48, 43.65), (22.36, 43.80), (22.41, 44.00), (22.62, 44.06),
)
_WEST, _NORTH, _WIDTH, _HEIGHT = 22.1, 44.35, 6.75, 3.25
SIZE = (1000, 660)  # one degree of longitude is about 0.74 of a degree of latitude here


def point(longitude, latitude):
    return round((longitude - _WEST) / _WIDTH * SIZE[0], 1), round((_NORTH - latitude) / _HEIGHT * SIZE[1], 1)


OUTLINE = ' '.join('{},{}'.format(*point(*place)) for place in _BORDER)


def dots(rows):
    """[{'x', 'y', 'r', 'name', 'value', 'named'}] for the cities on the map; the area of a dot is the number."""
    known = [(key, value) for key, value in rows if key in CITIES]
    top = max((value for _, value in known), default=0)
    found, taken = [], []
    for key, value in sorted(known, key=lambda row: -row[1]):
        x, y = point(*CITIES[key][1:])
        name, radius = CITIES[key][0], round(7 + 27 * (value / top) ** 0.5, 1)
        # A name is written only where it does not cover another one; the list has them all.
        width, line = len(name) * 7 + 10, y + radius + 22
        free = all(abs(x - other_x) > width + other_width or abs(line - other_line) > 30 for other_x, other_line, other_width in taken)
        if free:
            taken.append((x, line, width))
        found.append({'key': key, 'name': name, 'value': value, 'r': radius, 'x': x, 'y': y, 'named': free})
    return found
