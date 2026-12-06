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
MIX_SWITCH = 195
LOOKAHEAD = 90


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
    probe_window: tuple = (0, float("inf"))
    lookahead: bool = False
    use_wip_tiebreak: bool = False


@dataclass
class Station:
    queue: deque = field(default_factory=deque)
    family: str | None = None
    current: Order | None = None
    helper: bool = False
    busy: float = 0.
    setup: float = 0.
    nominal_end: float = 0.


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
    shift_on_time: float
    shift_prerelease: float
    decisions: tuple
    trace: tuple


def make_orders(mix, seed, lots=30, pattern="random"):
    """Same sizes, arrival times, rush flags and variates across mix alternatives."""
    if mix not in MIXES or lots < 10 or lots % 2:
        raise ValueError("Use a known mix and an even number of at least ten lots.")
    if pattern not in ("random", "uniform", "shift") or (pattern != "random" and mix != "balanced"):
        raise ValueError("Uniform and shift patterns require the balanced mix.")
    rng = Random(seed)
    a, b, _ = (round(lots * weight / 10) for weight in MIXES[mix])
    counts = (a, b, lots - a - b)
    if pattern == "random":
        labels = [family for family, count in zip(FAMILIES, counts) for _ in range(count)]
        rng.shuffle(labels)
    else:
        first_a = round(.2 * lots) if pattern == "uniform" else round(.3 * lots)
        first_b = counts[1] // 2
        first = (first_a, first_b, lots // 2 - first_a - first_b)
        second = tuple(total - used for total, used in zip(counts, first))
        labels = []
        for segment in (first, second):
            half = [family for family, count in zip(FAMILIES, segment) for _ in range(count)]
            rng.shuffle(half)
            labels.extend(half)
    rng = Random(seed + 541_227)
    sizes = [rng.randint(8, 16) for _ in range(lots)]
    arrivals = [390 * (i + rng.random()) / lots for i in range(lots)]
    rush = set(rng.sample(range(lots), max(1, lots // 6)))
    sigma = .16
    noise = [tuple(rng.lognormvariate(-sigma**2 / 2, sigma) for _ in STATIONS)
             for _ in range(lots)]
    return sorted((Order(i, labels[i], sizes[i], arrivals[i],
                   arrivals[i] + (66 if i in rush else 120), noise[i], i in rush)
                   for i in range(lots)), key=lambda o: (o.arrival, o.id))


def validate(orders, policy, horizon):
    if not orders or not math.isfinite(horizon) or horizon <= 0:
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
    if policy.lookahead and policy.wip_cap is None:
        raise ValueError("Lookahead requires a fixed WIP limit.")
    if (len(policy.speeds) != len(STATIONS)
            or not all(math.isfinite(x) and x > 0 for x in (*policy.speeds, policy.glue_setup))
            or not 0 <= policy.helper_gain < 1):
        raise ValueError("Service multipliers and helper gain are out of range.")


def nominal_projection(stations, backlog, now, limit, cap, hold_until, target, policy):
    """Project only released work and already visible orders. Do not use actual future durations."""
    waiting = deque(backlog)
    station_queues = [deque(station.queue) for station in stations]
    previous_styles = [station.family for station in stations]
    active = [station.current for station in stations]
    helper = next((i for i, station in enumerate(stations) if station.helper), None)
    work = list(waiting)
    for i, queue in enumerate(station_queues):
        work.extend(queue)
        if active[i] is not None:
            work.append(active[i])
    count = len(work) - len(waiting)
    events = []
    for i, station in enumerate(stations):
        if active[i] is not None:
            heappush(events, (max(now, station.nominal_end), i))
    if hold_until > now:
        heappush(events, (hold_until, 3))
    finish = {}
    area, previous = 0., now
    time = now
    while time <= limit:
        area += count * (time - previous)
        previous = time
        while events and events[0][0] <= time:
            _, i = heappop(events)
            if i == 3:
                continue
            order, active[i] = active[i], None
            if helper == i:
                helper = None
            if i == 2:
                finish[order.id] = time
                count -= 1
            else:
                station_queues[i + 1].append(order)
        while waiting and count < cap and time >= hold_until:
            station_queues[0].append(waiting.popleft())
            count += 1
        for i, queue in enumerate(station_queues):
            if active[i] is not None or not queue:
                continue
            order = queue.popleft()
            setup = setup_minutes(i, previous_styles[i], order.family, policy)
            duration = PROCESS[order.family][i] * order.pairs
            if i == target and helper is None and policy.helper_gain:
                helper = i
                duration *= 1 - policy.helper_gain
            active[i] = order
            previous_styles[i] = order.family
            heappush(events, (time + setup + duration, i))
        if not events or events[0][0] > limit:
            area += count * (limit - previous)
            break
        time = events[0][0]
    late = sum(order.due <= limit and finish.get(order.id, math.inf) > order.due for order in work)
    pairs = sum(order.pairs for order in work if order.id in finish)
    return late, -pairs, round(area, 8)


def setup_minutes(index, previous_style, family, policy):
    if previous_style is None or previous_style == family:
        return 0.
    base = CHANGE[index][FAMILIES.index(previous_style)]
    return base * policy.glue_setup if index == 1 else base


def simulate(orders, policy, horizon=HORIZON, trace=False):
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
    deferred = {}
    decisions, event_trace = [], []

    def record(now, event, order, index=None):
        if trace:
            event_trace.append({
                "order_id": f"O{order.id:03}", "batch_id": f"B{order.id:03}",
                "station": STATIONS[index] if index is not None else None,
                "time_min": now, "event": event, "due_min": order.due, "family": order.family,
            })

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
                record(now, "station_finished", order, index)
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
                record(now, "order_arrived", item)
            elif kind == 2:
                review = True
                schedule(now + REVIEWS, 2)

        while backlog and (policy.wip_cap is None or in_line < policy.wip_cap):
            order = backlog[0]
            hold_end = deferred.get(order.id)
            if hold_end is not None and now < hold_end:
                break
            if policy.lookahead and hold_end is None and now < horizon:
                next_review = (int(now // REVIEWS) + 1) * REVIEWS
                end = min(horizon, now + LOOKAHEAD)
                if next_review < end:
                    common = (stations, backlog, now, end, policy.wip_cap)
                    immediate = nominal_projection(*common, now, target, policy)
                    delay = nominal_projection(*common, next_review, target, policy)
                    defer = delay < immediate if policy.use_wip_tiebreak else delay[:2] < immediate[:2]
                    if trace:
                        decisions.append({
                            "time_min": now, "batch_id": f"B{order.id:03}",
                            "backlog": len(backlog), "station_queues": [len(s.queue) for s in stations],
                            "in_process": [s.current is not None for s in stations],
                            "immediate": immediate, "delay": delay,
                            "decision": "defer" if defer else "release",
                        })
                    if defer:
                        deferred[order.id] = next_review
                        schedule(next_review, 3)
                        break
            backlog.popleft()
            stations[0].queue.append(order)
            released[order.id] = now
            record(now, "released", order)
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
            setup = setup_minutes(i, s.family, order.family, policy)
            factor = policy.speeds[i] if policy.probe_window[0] <= now < policy.probe_window[1] else 1.
            nominal = PROCESS[order.family][i] * order.pairs * factor
            if i == target and helper_owner is None and policy.helper_gain:
                helper_owner = i
                s.helper = True
                nominal *= 1 - policy.helper_gain
                helped[i] += max(0., min(horizon, now + setup + nominal * order.noise[i]) - now)
            s.nominal_end = now + setup + nominal
            end = now + setup + nominal * order.noise[i]
            if setup:
                record(now, "changeover_started", order, i)
                record(now + setup, "changeover_finished", order, i)
            record(now + setup, "processing_started", order, i)
            s.family, s.current = order.family, order
            s.busy += max(0., min(end, horizon) - now)
            s.setup += max(0., min(now + setup, horizon) - now)
            if now < horizon:
                for window in range(int(now // 60), min(len(windows), math.ceil(end / 60))):
                    windows[window][i] += max(0., min(end, horizon, (window + 1) * 60) - max(now, window * 60))
            schedule(end, 0, i)
        assert in_line == sum(len(s.queue) + (s.current is not None) for s in stations)
        assert policy.wip_cap is None or in_line <= policy.wip_cap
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
        shift_on_time=rate([o for o in orders if o.due <= horizon]),
        shift_prerelease=(
            sum(min(horizon, released[o.id]) - o.arrival for o in orders if o.arrival <= horizon)
            / max(1, sum(o.arrival <= horizon for o in orders))
        ),
        decisions=tuple(decisions),
        trace=tuple(sorted(event_trace, key=lambda row: row["time_min"])),
    )
