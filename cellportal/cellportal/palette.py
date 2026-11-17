"""The portal's colours, in one place for the server's SVG and the explorer (which gets them as JSON).

They are the dataviz method's reference palette, checked on 2026-11-17 with its validate_palette.js against the light
surface below. Its rules, as the portal applies them:
- Identity (categorical) uses the eight hues in this fixed order, never cycled or generated. Scatter forms (the
  explorer) carry at most three at once (the first three pass all-pairs); the other cells are drawn neutral, and the
  labels' names are drawn on the plot.
- Magnitude (expression) uses one hue, blue, light to dark. Ordered levels (timepoints, stages) use the ordinal
  steps below, which pass the ordinal checks for 2 to 5 levels.
- The pages are light only, as salmobase is, so there is no dark set.
"""

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
AXIS = "#c3c2b7"
NEUTRAL = "#c3c2b7"   # cells not highlighted, or not expressing (recessive, below 2:1 on the surface by intent)

CATEGORICAL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"]
SCATTER_MAX = 3

BLUE = {100: "#cde2fb", 150: "#b7d3f6", 200: "#9ec5f4", 250: "#86b6ef", 300: "#6da7ec", 350: "#5598e7",
        400: "#3987e5", 450: "#2a78d6", 500: "#256abf", 550: "#1c5cab", 600: "#184f95", 650: "#104281",
        700: "#0d366b"}
RAMP = list(BLUE.values())  # sequential, near zero -> high

ORDINAL = {
    1: ["#2a78d6"],
    2: ["#6da7ec", "#184f95"],
    3: ["#86b6ef", "#3987e5", "#184f95"],
    4: ["#86b6ef", "#5598e7", "#256abf", "#104281"],
    5: ["#86b6ef", "#5598e7", "#2a78d6", "#1c5cab", "#0d366b"],
}


def _rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def _hex(rgb):
    return "#" + "".join(f"{max(0, min(255, round(c))):02x}" for c in rgb)


def ramp(t):
    """The sequential colour at t in [0, 1] (between the ramp's documented steps)."""
    t = 0.0 if t != t else max(0.0, min(1.0, float(t)))  # NaN -> 0
    x = t * (len(RAMP) - 1)
    i = min(int(x), len(RAMP) - 2)
    a, b = _rgb(RAMP[i]), _rgb(RAMP[i + 1])
    f = x - i
    return _hex([a[k] + (b[k] - a[k]) * f for k in range(3)])


def ordinal(n):
    """n ordered levels -> colours, or None past five (then position and labels carry the levels)."""
    return ORDINAL.get(n)


def levels(n, is_ordinal):
    """Colours for a condition's n levels: the ordinal steps, or the categorical slots; None when there are too many."""
    if is_ordinal:
        return ordinal(n)
    return CATEGORICAL[:n] if n <= len(CATEGORICAL) else None


def text_on(fill):
    """White or near-black text inside a fill, by its luminance."""
    r, g, b = (c / 255 for c in _rgb(fill))
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    lum = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    return "#ffffff" if lum < 0.36 else INK


def for_js():
    return {"surface": SURFACE, "ink": INK, "ink2": INK_2, "muted": MUTED, "grid": GRID, "neutral": NEUTRAL,
            "categorical": CATEGORICAL, "scatter_max": SCATTER_MAX, "ramp": RAMP, "ordinal": ORDINAL}
