"""Phase labels from exact UTC ephemeris events, independent of illumination."""
from datetime import timezone

PHASES = ('Nów', 'Pierwsza kwadra', 'Pełnia', 'Ostatnia kwadra')
BETWEEN = ('Przybywający sierp', 'Garbaty przybywający', 'Garbaty ubywający', 'Malejący sierp')

def classify_phase(now, events, window_hours=12):
    """events: (aware datetime, phase index), bracketing now. ±12 h display convention."""
    now = now.astimezone(timezone.utc)
    events = sorted((t.astimezone(timezone.utc), i) for t, i in events)
    nearest, idx = min(events, key=lambda e: abs(e[0]-now))
    waxing = max((e for e in events if e[0] <= now), default=events[0])[1] in (0, 1)
    if abs((nearest-now).total_seconds()) <= window_hours*3600:
        return PHASES[idx], waxing
    previous = max(e for e in events if e[0] <= now)
    return BETWEEN[previous[1]], waxing

def phase_from_ephem(now, ephem):
    date = ephem.Date(now.astimezone(timezone.utc).replace(tzinfo=None))
    events = []
    for i, suffix in enumerate(('new_moon','first_quarter_moon','full_moon','last_quarter_moon')):
        for direction in ('previous','next'):
            t = getattr(ephem, direction+'_'+suffix)(date).datetime().replace(tzinfo=timezone.utc)
            events.append((t,i))
    return classify_phase(now, events)
