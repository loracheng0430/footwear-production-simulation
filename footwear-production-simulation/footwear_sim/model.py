"""Finite-horizon, terminating discrete-event simulation in minutes and pairs."""
from collections import deque
from dataclasses import dataclass, field
from heapq import heappop, heappush
import math
from random import Random

STATIONS = ("lasting", "gluing", "bonding")
FAMILIES = ("A", "B", "C")
# Synthetic minutes per pair. Each row is a route profile, not a factory measurement.
PROCESS = {"A": (.86, .46, .49), "B": (.47, .92, .51), "C": (.56, .54, .95)}
CHANGE = ((4, 5, 5), (6, 6, 7), (4, 4, 5))
MIXES = {"A-heavy": (6, 2, 2), "balanced": (4, 3, 3),
         "B-heavy": (2, 6, 2), "C-heavy": (2, 2, 6)}
HORIZON = 480
REVIEWS = 15


@dataclass(frozen=True)
class Order:
    id: int
    family: str
    pairs: int
    arrival: float
    due: float
    noise: tuple
    rush: bool = False


@dataclass(frozen=True)
class Policy:
    name: str
    wip_cap: int | None = None
    adaptive: bool = False
    delay: int = 0
    speeds: tuple = (1., 1., 1.)
    glue_setup: float = 1.
    helper_gain: float = .20


@dataclass
class Station:
    queue: deque = field(default_factory=deque)
    family: str | None = None
    current: Order | None = None
    helper: bool = False
    busy: float = 0.
    setup: float = 0.


@dataclass
class Result:
    fill: dict
    on_time: float
    regular_on_time: float
    rush_on_time: float
    tardiness: float
    throughput: int
    wip: float
    prerelease: float
    setup: float
    utilization: tuple
    hours_helped: tuple
    windows: tuple
    completed: dict
    released: dict


def make_orders(mix, seed, lots=30):
    """Same sizes, arrival times, rush flags and variates across mix alternatives."""
    if mix not in MIXES or lots < 10 or lots % 10:
        raise ValueError("Use a known mix and a positive multiple of ten lots.")
    rng = Random(seed)
    labels = [f for f, count in zip(FAMILIES, MIXES[mix]) for _ in range(count * lots // 10)]
    rng.shuffle(labels)
    rng = Random(seed + 541_227)
    sizes = [rng.randint(8, 16) for _ in range(lots)]
    arrivals = [i * 390 / (lots - 1) + rng.uniform(0, 4) for i in range(lots)]
    rush = set(rng.sample(range(lots), max(1, lots // 6)))
    sigma = .16
    noise = [tuple(rng.lognormvariate(-sigma**2 / 2, sigma) for _ in STATIONS)
             for _ in range(lots)]
    return sorted((Order(i, labels[i], sizes[i], arrivals[i],
                   arrivals[i] + (66 if i in rush else 120), noise[i], i in rush)
                   for i in range(lots)), key=lambda o: (o.arrival, o.id))


def validate(orders, policy, horizon):
    if not orders or horizon <= 0:
        raise ValueError("Orders and a positive observation horizon are required.")
    ids = {o.id for o in orders}
    if len(ids) != len(orders):
        raise ValueError("Order IDs must be unique.")
    for order in orders:
        if (order.family not in PROCESS or order.pairs < 1 or order.arrival < 0
                or order.due < order.arrival or len(order.noise) != len(STATIONS)
                or not all(math.isfinite(x) and x > 0 for x in order.noise)
                or not math.isfinite(order.arrival) or not math.isfinite(order.due)):
            raise ValueError("Invalid order.")
    if (policy.wip_cap is not None and policy.wip_cap < 1) or policy.delay < 0 or policy.delay % REVIEWS:
        raise ValueError("A WIP limit must be positive. Delay must be a multiple of the review interval.")
    if (len(policy.speeds) != len(STATIONS)
            or not all(math.isfinite(x) and x > 0 for x in (*policy.speeds, policy.glue_setup))
            or not 0 <= policy.helper_gain < 1):
        raise ValueError("Service multipliers and helper gain are out of range.")


def simulate(orders, policy, horizon=HORIZON):
    """Priority: completions, arrivals, review, release, then dispatch at equal times."""
    orders = list(orders)
    validate(orders, policy, horizon)
    events, seq = [], 0

    def schedule(time, kind, item=None):
        nonlocal seq
        seq += 1
        heappush(events, (time, kind, seq, item))

    for order in orders:
        schedule(order.arrival, 1, order)
    if policy.adaptive:
        schedule(0, 2)

    stations = [Station() for _ in STATIONS]
    backlog, observed = deque(), {}
    released, completed = {}, {}
    windows = [[0. for _ in STATIONS] for _ in range(math.ceil(horizon / 60))]
    helped = [0. for _ in STATIONS]
    target, helper_owner = 1, None
    in_line, wip_area, previous = 0, 0., 0.

    def pressure(index, now):
        station = stations[index]
        # Only physically queued batches are counted. Upstream flow is not a forecast.
        return sum(PROCESS[o.family][index] * o.pairs
                   * (1.5 if o.due - now < 60 else 1.) for o in station.queue)

    while len(completed) < len(orders):
        now = events[0][0]
        wip_area += in_line * (min(now, horizon) - min(previous, horizon))
        previous = now
        batch = []
        while events and events[0][0] == now:
            batch.append(heappop(events))
        review = False
        for _, kind, _, item in batch:
            if kind == 0:
                index = item
                s = stations[index]
                order = s.current
                s.current = None
                if s.helper:
                    assert helper_owner == index
                    helper_owner = None
                    s.helper = False
                if index == len(STATIONS) - 1:
                    in_line -= 1
                    completed[order.id] = now
                else:
                    stations[index + 1].queue.append(order)
            elif kind == 1:
                backlog.append(item)
            else:
                review = True
                schedule(now + REVIEWS, 2)

        while backlog and (policy.wip_cap is None or in_line < policy.wip_cap):
            order = backlog.popleft()
            stations[0].queue.append(order)
            released[order.id] = now
            in_line += 1
        if review:
            observed[now] = tuple(pressure(i, now) for i in range(2))
            snapshot = observed.get(now - policy.delay)
            if snapshot and max(snapshot) > 0:
                target = max(range(2), key=lambda i: (snapshot[i], i))

        # A helper serves one station at a time and is committed until its batch completes.
        for i, s in enumerate(stations):
            if s.current is not None or not s.queue:
                continue
            order = s.queue.popleft()
            setup = (CHANGE[i][FAMILIES.index(s.family)] if s.family is not None
                     and order.family != s.family else 0.)
            if i == 1:
                setup *= policy.glue_setup
            run = PROCESS[order.family][i] * order.pairs * order.noise[i] * policy.speeds[i]
            if i == target and helper_owner is None and policy.helper_gain:
                helper_owner = i
                s.helper = True
                run *= 1 - policy.helper_gain
                helped[i] += max(0., min(horizon, now + setup + run) - now)
            end = now + setup + run
            s.family, s.current = order.family, order
            s.busy += max(0., min(end, horizon) - now)
            s.setup += max(0., min(now + setup, horizon) - now)
            if now < horizon:
                for window in range(int(now // 60), min(len(windows), math.ceil(end / 60))):
                    windows[window][i] += max(0., min(end, horizon, (window + 1) * 60) - max(now, window * 60))
            schedule(end, 0, i)
        assert in_line == sum(len(s.queue) + (s.current is not None) for s in stations)
    assert len(released) == len(completed) == len(orders)

    def rate(group):
        return sum(completed[o.id] <= o.due for o in group) / len(group) if group else float("nan")

    return Result(
        fill={f: sum(o.pairs for o in orders if o.family == f) for f in FAMILIES},
        on_time=rate(orders),
        regular_on_time=rate([o for o in orders if not o.rush]),
        rush_on_time=rate([o for o in orders if o.rush]),
        tardiness=sum(max(0., completed[o.id] - o.due) for o in orders) / len(orders),
        throughput=sum(o.pairs for o in orders if completed[o.id] <= horizon),
        wip=wip_area / horizon,
        prerelease=sum(released[o.id] - o.arrival for o in orders) / len(orders),
        setup=sum(s.setup for s in stations),
        utilization=tuple(s.busy / horizon for s in stations),
        hours_helped=tuple(x / 60 for x in helped),
        windows=tuple(tuple(x / min(60, horizon - i * 60) for x in w) for i, w in enumerate(windows)),
        completed=completed, released=released,
    )
