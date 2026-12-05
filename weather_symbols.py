"""Qualify a provider's condition without mixing places or time intervals."""

STORMS = (95, 96, 97, 99)


def met_context(symbol):
    symbol = symbol or ''
    kind = next((name for name in ('sleet', 'snow', 'rain') if name in symbol), None)
    if 'thunder' not in symbol:
        kind = None
    day = {'day': 1, 'night': 0}.get(symbol.partition('_')[2])
    return {'kind': kind, 'day': day, 'breaks': 'showers' in symbol and day is not None}


def om_context(code, rain, showers, snow, day, clouds, visibility=None, humidity=None):
    kind = None
    if code in (95, 97) and None not in (rain, showers, snow):
        liquid = rain + showers > 0
        if snow > 0:
            kind = 'sleet' if liquid else 'snow'
        elif liquid:
            kind = 'rain'
    context = {'kind': kind, 'day': day, 'breaks': clouds is not None and 0 < clouds < 75}
    # Conservative display estimate, only for otherwise fair daytime conditions.
    if (day == 1 and code in (0, 1, 2) and clouds is not None and 0 <= clouds < 75
            and humidity is not None and 95 <= humidity <= 100
            and visibility is not None and 1000 <= visibility <= 5000):
        context['mist_visibility'] = visibility
    return context


def storm_text(code, kind):
    names = {'rain': ('burza z deszczem', 'Burza/deszcz'),
             'snow': ('burza śnieżna', 'Burza/śnieg'),
             'sleet': ('burza z deszczem ze śniegiem', 'Burza/miks')}
    if code in (95, 97) and kind in names:
        name, short = names[kind]
        return ('Silna ' + name if code == 97 else name.capitalize()), short
    return None
