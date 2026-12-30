from bisect import bisect_left
from math import dist
from random import Random

import pytest
from rattle_frechet import frechet_batch, frechet_tracks_batch
from shapely import LineString, frechet_distance


def _oracle(a, b):
    costs = {(i, j): dist(p, q) for i, p in enumerate(a) for j, q in enumerate(b)}
    end = (len(a) - 1, len(b) - 1)
    for limit in sorted(set(costs.values())):
        todo = [(0, 0)]
        seen = set()
        while todo:
            cell = todo.pop()
            if cell in seen or cell not in costs or costs[cell] > limit:
                continue
            if cell == end:
                return limit
            seen.add(cell)
            i, j = cell
            todo.extend([(i + 1, j), (i, j + 1), (i + 1, j + 1)])
    raise AssertionError("No path at the maximum leash length")


def _pairs():
    rng = Random(271828)
    for n in range(2, 9):
        for _ in range(12):
            a = [(rng.randrange(-8, 9), rng.randrange(-8, 9)) for _ in range(n)]
            b = [(rng.randrange(-8, 9), rng.randrange(-8, 9)) for _ in range(n)]
            yield (a, b)


def test_flood_fill_oracle():
    pairs = list(_pairs())
    expected = [_oracle(a, b) for a, b in pairs]
    assert frechet_batch(pairs) == pytest.approx(expected, rel=1e-14)
    assert frechet_batch([(b, a) for a, b in pairs]) == pytest.approx(
        expected, rel=1e-14
    )


def test_reference_package():
    from frechetdist import frdist

    pairs = list(_pairs())
    assert frechet_batch(pairs) == pytest.approx([frdist(*p) for p in pairs], rel=1e-14)


def test_waiting_reversal_extremes_and_identity():
    path = [(0, 0), (3, 4), (3, 4)]
    delayed = [(0, 0), (0, 0), (3, 4)]
    low = [(-20000, -20000)] * 2
    high = [(20000, 20000)] * 2
    pairs = [(path, delayed), (path, path[::-1]), (low, high), (path, path)]
    assert frechet_batch(pairs) == pytest.approx(
        [0, 5, dist(low[0], high[0]), 0], rel=1e-14
    )


def test_long_path():
    a = [(i, -i) for i in range(4096)]
    b = [(i + 3, 4 - i) for i in range(4096)]
    assert frechet_batch([(a, b)]) == [5.0]


@pytest.mark.parametrize(
    "invalid",
    [
        ([], []),
        ([(0, 0)], [(0, 0)]),
        ([(0, 0)] * 2, [(0, 0)] * 3),
        ([(0, 0)] * 4097, [(0, 0)] * 4097),
        ([(20001, 0)] * 2, [(0, 0)] * 2),
        ([(0, 0)] * 2, [(0, -20001)] * 2),
        ([(0, 0)] * 2, [(1.5, 0)] * 2),
        ([(0, 0)] * 2, [(1, 2, 3)] * 2),
    ],
)
def test_invalid_curves(invalid):
    with pytest.raises(ValueError):
        frechet_batch([invalid])


def test_track_distances_against_shapely():
    assert frechet_tracks_batch([]) == []
    rng = Random(713)

    def track(n):
        return [(40.0 * i, rng.uniform(-24, 24)) for i in range(n)]

    pairs = [(track(rng.randint(2, 24)), track(rng.randint(2, 24))) for _ in range(96)]
    expected = [frechet_distance(LineString(a), LineString(b)) for a, b in pairs]
    assert frechet_tracks_batch(pairs) == pytest.approx(expected, rel=1e-13)
    assert frechet_tracks_batch([(b, a) for a, b in pairs]) == pytest.approx(
        expected, rel=1e-13
    )


def _reachable_distance(a, b):
    """Find the first distance threshold allowing a monotone path across the grid."""
    grid = {(i, j): dist(x, y) for i, x in enumerate(a) for j, y in enumerate(b)}
    end = (len(a) - 1, len(b) - 1)

    def reachable(limit):
        pending = [(0, 0)]
        visited = set()
        while pending:
            cell = pending.pop()
            if cell in visited or cell not in grid or grid[cell] > limit:
                continue
            if cell == end:
                return True
            visited.add(cell)
            i, j = cell
            pending.extend([(i + 1, j), (i, j + 1), (i + 1, j + 1)])
        return False

    thresholds = sorted(set(grid.values()))
    return thresholds[bisect_left(thresholds, True, key=reachable)]


def test_irregular_tracks_against_threshold_search():
    rng = Random(712)

    def track(n):
        return [(rng.uniform(-320, 320), rng.uniform(-240, 240)) for _ in range(n)]

    pairs = [(track(rng.randint(2, 24)), track(rng.randint(2, 24))) for _ in range(96)]
    expected = [_reachable_distance(a, b) for a, b in pairs]
    assert frechet_tracks_batch(pairs) == pytest.approx(expected, rel=1e-13)
    assert frechet_tracks_batch([(b, a) for a, b in pairs]) == pytest.approx(
        expected, rel=1e-13
    )


def test_track_waiting_extremes_and_max_size():
    a = [(-0.25, 0.0), (0.5, 1.0)]
    b = [a[0]] * 4095 + [a[1]]
    low = [(-1000000000.0, 0.0)] * 2
    high = [(1000000000.0, -0.0)] * 3
    assert frechet_tracks_batch([(a, b), (a, a[::-1]), (low, high)]) == [
        0.0,
        1.25,
        2000000000.0,
    ]


@pytest.mark.parametrize(
    "invalid",
    [
        [],
        [(0, 0)],
        [(0, 0)] * 4097,
        [(0, 0, 1)] * 2,
        [(float("nan"), 0)] * 2,
        [(0, float("inf"))] * 2,
        [(-1000000000.0 - 0.5, 0)] * 2,
        [(0, 1000000000.0 + 0.5)] * 2,
        [("0", 1)] * 2,
    ],
    ids=["empty", "short", "long", "3d", "nan", "infinite", "low", "high", "string"],
)
def test_invalid_track(invalid):
    valid = [(0.0, 0.0), (0.2, 0.7)]
    with pytest.raises(ValueError):
        frechet_tracks_batch([(valid, valid), (invalid, valid)])


def test_reject_foreign_operation():
    import struct

    import pytest
    import rattle_frechet as local

    with pytest.raises(local.InvalidInput):
        local._send(bytearray(struct.pack("<III", 9999, 0, 0)))
