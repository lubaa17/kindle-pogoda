"""Original monochrome weather warning pictograms."""
from html import escape
import unicodedata


TRIANGLE = "M14.1 4.3Q16 1.2 17.9 4.3L30 25.3Q31.8 28.5 28 28.5H4Q.2 28.5 2 25.3Z"
THERMOMETER = "M14 20v-6a1.5 1.5 0 0 0-3 0v6a2.5 2.5 0 1 0 3 0Zm-1.5-2.6v4.3"
CLOUD = "M11 18a2.4 2.4 0 0 1 .8-4.7 4.2 4.2 0 0 1 7.6.1 2.4 2.4 0 0 1 .9 4.6Z"
FLAKE = "M16 12v8m-3.5-6 7 4m0-4-7 4"
RAIN = "M11 20l-2 4m7-4-2 4m7-4-2 4"
SHAPES = {
    "susza hydrologiczna": "M16 11v9m-3-3 3 3 3-3M8 24q2-2 4 0t4 0t4 0t4 0",
    "stanow wody": "M16 20v-9m-3 3 3-3 3 3M8 24q2-2 4 0t4 0t4 0t4 0",
    "upal": THERMOMETER + "M17 18h6m-3-3v6",
    "silny mroz": THERMOMETER + "M17 18h6",
    "silny wiatr": "M11 13v12m-2 0h4m-2-10.5 13 3-1 3.4-12-1.3Zm5 1.2-.5 4m4.5-3-.6 3.6",
    "burz": "M16 12l-4.3 7h3.8l-1.1 5.5 6-7.7h-3.8l1.5-4.8Z",
    "grad": CLOUD + "M10 22h1m4 0h1m4 0h1",
    "intensywne opady deszczu": CLOUD + RAIN,
    "opady marznace": CLOUD + RAIN + "M8 26h16",
    "intensywne opady sniegu": FLAKE + "M10 21v5m-2-4 4 3m0-3-4 3M22 21v5m-2-4 4 3m0-3-4 3",
    "zawieje": FLAKE + "M8 23h13q3 0 2-2m-13 5h14",
    "mgla intensywnie": FLAKE + "M9 22h14M7 25h18",
    "gesta mgla": "M12 14h8m-10 3.6h12m-14 3.6h16M7 25h18",
    "oblodzenie": "M14 15h4l4 4h-12Zm-5.5 8h15m-14.5 2.5h8m2.5 0h4",
    "przymrozk": THERMOMETER + "M20 15v7m-3-5.3 6 3.6m0-3.6-6 3.6",
    "roztop": "M16 12q-4 6-4 8a4 4 0 0 0 8 0q0-2-4-8ZM8 26h16",
}
DEFAULT = "M16 12v8m0 4h.01"


def warning_icon(name):
    key = unicodedata.normalize("NFKD", name.casefold().replace("ł", "l")).encode("ascii", "ignore").decode()
    motif = next((shape for term, shape in SHAPES.items() if term in key), DEFAULT)
    return ('<svg class="weather-alert-icon" viewBox="0 0 32 32" width="32" height="32"'
            f' role="img" aria-label="{escape(name)}" fill="none" stroke="currentColor"'
            ' stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="{TRIANGLE}" stroke-width="1.8"/><path d="{motif}" stroke-width="1.6"/></svg>')
