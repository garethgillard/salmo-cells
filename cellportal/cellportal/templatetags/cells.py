"""{% icon "name" %}: the portal's icons, inline SVG drawn with a round 2 px stroke in the text's colour (24 x 24), so
they need no icon font or file and take the colour and size of the text around them."""
from django import template
from django.utils.safestring import mark_safe

from .. import palette

register = template.Library()

ICONS = {
    # the brand (2026-11-29, beside salmo-snp's): a cell in warm grey, its nucleus and a granule in the accent
    "brand": '<circle class="sc-brand-cell" cx="12" cy="12" r="8.75"/><circle cx="13.7" cy="10.3" r="3.3" fill="currentColor"/>'
             '<path d="M8.3 15.4h.01"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.4-4.4"/>',
    "explore": '<circle cx="7" cy="15.5" r="3"/><circle cx="15.5" cy="8.5" r="3.5"/><circle cx="17.5" cy="18" r="1.6"/>'
               '<circle cx="6" cy="6" r="1.4"/>',
    "datasets": '<path d="M12 3.5l8.5 4.5-8.5 4.5-8.5-4.5z"/><path d="M3.5 12.5l8.5 4.5 8.5-4.5"/><path d="M3.5 16.5l8.5 4.5 8.5-4.5"/>',
    "celltype": '<circle cx="12" cy="12" r="8.5"/><circle cx="13.5" cy="10.5" r="3"/><path d="M7.5 15.5h.01"/>',
    "marker": '<path d="M3.5 12.5V4.5a1 1 0 0 1 1-1h8l8.5 8.5-9 9z"/><circle cx="8.5" cy="8.5" r="1.5"/>',
    "gene": '<path d="M8 3c0 5 8 4 8 9s-8 4-8 9"/><path d="M16 3c0 5-8 4-8 9s8 4 8 9"/><path d="M9.5 6h5M9.5 18h5"/>',
    "info": '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5.5M12 7.5v.01"/>',
    "help": '<circle cx="12" cy="12" r="8.5"/><path d="M9.6 9.4a2.5 2.5 0 0 1 4.8.9c0 1.7-2.4 2.2-2.4 3.7M12 16.8v.01"/>',
    "download": '<path d="M12 4v11M7 10.5l5 5 5-5"/><path d="M4.5 17.5v2h15v-2"/>',
    "paper": '<path d="M6.5 3.5h8l4 4v13h-12z"/><path d="M14 3.5v4.5h4.5M9.5 12.5h6M9.5 16h4"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.66 0l3-3a4 4 0 0 0-5.66-5.66l-1 1"/><path d="M14 10a4 4 0 0 0-5.66 0l-3 3a4 4 0 0 0 5.66 5.66l1-1"/>',
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "chevron": '<path d="M9.5 5.5l6.5 6.5-6.5 6.5"/>',
    "external": '<path d="M14 4h6v6M20 4l-8.5 8.5"/><path d="M18 14v5.5a.5.5 0 0 1-.5.5h-13a.5.5 0 0 1-.5-.5v-13a.5.5 0 0 1 .5-.5H10"/>',
    "tissue": '<path d="M4 8c2.5-3.5 6-1 8-3s5.5-2 8 1.5v10c-2.5 3.5-6 1-8 3s-5.5 2-8-1.5z"/><circle cx="9" cy="11" r="1"/>'
              '<circle cx="14.5" cy="13.5" r="1"/>',
    "microscope": '<path d="M9 4.5l3.5-1.5 3 7-3.5 1.5z"/><path d="M11.5 12.5l1 2"/><path d="M17 11.5a5.5 5.5 0 0 1-8.5 7.5"/>'
                  '<path d="M5 20.5h14"/>',
    "book": '<path d="M12 6.5c-2-1.7-5-2-8-1.5v13c3-.5 6-.2 8 1.5 2-1.7 5-2 8-1.5V5c-3-.5-6-.2-8 1.5z"/><path d="M12 6.5V19.5"/>',
    "fish": '<path d="M3 12c3-4.5 9-5.5 13-2.5L20.5 6v12L16 14.5C12 17.5 6 16.5 3 12z"/><path d="M8 11.5v.01"/>',
    "human": '<circle cx="12" cy="6" r="2.5"/><path d="M7 21v-6.5a5 5 0 0 1 10 0V21M9.5 21v-5M14.5 21v-5"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "copy": '<rect x="8.5" y="8.5" width="11" height="11" rx="2"/><path d="M15.5 8.5V6a1.5 1.5 0 0 0-1.5-1.5H6A1.5 1.5 0 0 0 4.5 6v8A1.5 1.5 0 0 0 6 15.5h2.5"/>',
    "split": '<rect x="3.5" y="4.5" width="7" height="15" rx="1.5"/><rect x="13.5" y="4.5" width="7" height="15" rx="1.5"/>',
    "virus": '<circle cx="12" cy="12" r="5"/><path d="M12 3v4M12 17v4M3 12h4M17 12h4M5.6 5.6l2.9 2.9M15.5 15.5l2.9 2.9M5.6 18.4l2.9-2.9M15.5 8.5l2.9-2.9"/>',
    "upload": '<path d="M12 15.5V4.5M7 9.5l5-5 5 5"/><path d="M4.5 17.5v2h15v-2"/>',
    "edit": '<path d="M4 20h4l10.5-10.5a2.1 2.1 0 0 0-3-3L5 17z"/><path d="M13.5 8l3 3"/>',
}


@register.simple_tag
def icon(name, label=""):
    """An icon; with a label it is the element's only name (aria-label), else it is decorative (hidden)."""
    body = ICONS[name]
    a11y = f'role="img" aria-label="{label}"' if label else 'aria-hidden="true"'
    return mark_safe(f'<svg class="sc-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
                     f'stroke-linecap="round" stroke-linejoin="round" focusable="false" {a11y}>{body}</svg>')


@register.simple_tag
def palette_css():
    """The colours of palette.py as the page's custom properties (base.html)."""
    return mark_safe(palette.css())


@register.simple_tag
def favicon():
    """The brand mark as the browser tab's icon (an inline SVG data URL in the accent colour)."""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{palette.ACCENT}" '
           f'color="{palette.ACCENT}" stroke-width="2.2" stroke-linecap="round">'
           + ICONS["brand"].replace('class="sc-brand-cell"', f'fill="{palette.GREY[200]}" stroke="{palette.GREY[300]}"')
           + '</svg>')
    return mark_safe('<link rel="icon" href="data:image/svg+xml,' + svg.replace("#", "%23").replace('"', "'")
                     .replace("<", "%3C").replace(">", "%3E") + '">')


@register.filter
def short_title(title):
    """A dataset's title without the species when it is Atlantic salmon (the portal's default), for cards."""
    t = str(title or "")
    for prefix in ("Atlantic salmon ", "Atlantic Salmon "):
        if t.startswith(prefix):
            t = t[len(prefix):]
            return t[:1].upper() + t[1:]
    return t


@register.filter
def shown(ds, key):
    """A dataset's values for a descriptive field, without the ones still to confirm."""
    return ds.shown(key)


@register.filter
def technology(text):
    """A technology without its bracketed detail: '10x Genomics Visium HD 3' v1 (Space Ranger 4.0.1, ...)' -> the part before."""
    return str(text or "").split(" (")[0]


@register.filter
def singular(name):
    """'cell types' -> 'cell type', 'authors' clusters' -> 'authors' cluster' (for 'each ...')."""
    name = str(name)
    return name[:-1] if name.endswith("s") else name
