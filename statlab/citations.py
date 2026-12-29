"""Automatic software citation generator for StatLab (APA 7, MLA 9, Chicago 17, IEEE, BibTeX)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from . import __app_name__, __author__, __repo_url__, __version__

_MONTHS_FULL = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)
_MONTHS_ABBR = (
    "Jan.", "Feb.", "Mar.", "Apr.", "May", "June",
    "July", "Aug.", "Sept.", "Oct.", "Nov.", "Dec.",
)
_MONTHS_IEEE = (
    "Jan.", "Feb.", "Mar.", "Apr.", "May", "Jun.",
    "Jul.", "Aug.", "Sep.", "Oct.", "Nov.", "Dec.",
)


@dataclass(frozen=True)
class CitationEntry:
    style_id: str
    style_name: str
    reference: str
    in_text: str


def _format_author(author: str) -> dict[str, str]:
    """Return style-specific author strings (apa, mla, chicago, ieee, bibtex, last)."""
    raw = author.strip()
    if "," in raw:
        last, given = [part.strip() for part in raw.split(",", 1)]
    elif " " in raw:
        parts = raw.split()
        given, last = " ".join(parts[:-1]), parts[-1]
    else:
        return {
            "apa": f"{raw}.",
            "mla": f"{raw}.",
            "chicago": f"{raw}.",
            "ieee": raw,
            "bibtex": raw,
            "last": raw,
        }

    initials = " ".join(f"{tok[0].upper()}." for tok in given.split() if tok)
    return {
        "apa": f"{last}, {initials}" if initials else f"{last}.",
        "mla": f"{last}, {given}." if given else f"{last}.",
        "chicago": f"{last}, {given}." if given else f"{last}.",
        "ieee": f"{initials} {last}".strip(),
        "bibtex": f"{last}, {given}" if given else last,
        "last": last,
    }


def generate_citations(
    *,
    access_date: date | None = None,
    include_access_date: bool = True,
    author: str = __author__,
    app_name: str = __app_name__,
    version: str = __version__,
    repo_url: str = __repo_url__,
) -> list[CitationEntry]:
    """Generate ready-to-paste citations for StatLab in 5 academic styles."""
    d = access_date or date.today()
    yr = d.year
    m_full = _MONTHS_FULL[d.month - 1]
    m_abbr = _MONTHS_ABBR[d.month - 1]
    m_ieee = _MONTHS_IEEE[d.month - 1]
    iso = d.isoformat()
    a = _format_author(author)

    if include_access_date:
        apa = f"{a['apa']} ({yr}). {app_name} (Version {version}) [Computer software]. GitHub. Retrieved {m_full} {d.day}, {yr}, from {repo_url}"
        mla = f"{a['mla']} {app_name}. Version {version}, GitHub, {yr}, {repo_url}. Accessed {d.day} {m_abbr} {yr}."
        chicago = f"{a['chicago']} {yr}. {app_name} (version {version}). GitHub. Accessed {m_full} {d.day}, {yr}. {repo_url}."
        ieee = f'{a["ieee"]}, "{app_name}," version {version}, {yr}. [Online]. Available: {repo_url}. [Accessed: {m_ieee} {d.day}, {yr}].'
        bib_note = f",\n  note    = {{Accessed: {iso}}}"
    else:
        apa = f"{a['apa']} ({yr}). {app_name} (Version {version}) [Computer software]. GitHub. {repo_url}"
        mla = f"{a['mla']} {app_name}. Version {version}, GitHub, {yr}, {repo_url}."
        chicago = f"{a['chicago']} {yr}. {app_name} (version {version}). GitHub. {repo_url}."
        ieee = f'{a["ieee"]}, "{app_name}," version {version}, {yr}. [Online]. Available: {repo_url}.'
        bib_note = ""

    bibtex = (
        f"@software{{statlab_{yr},\n"
        f"  author  = {{{a['bibtex']}}},\n"
        f"  title   = {{{{{app_name}}}: Visual Statistics and Publication Graphing Studio}},\n"
        f"  version = {{{version}}},\n"
        f"  year    = {{{yr}}},\n"
        f"  url     = {{{repo_url}}}{bib_note}\n"
        f"}}"
    )

    return [
        CitationEntry("apa", "APA (7th ed.)", apa, f"({a['last']}, {yr})"),
        CitationEntry("mla", "MLA (9th ed.)", mla, f"({a['last']})"),
        CitationEntry("chicago", "Chicago (17th ed.)", chicago, f"({a['last']} {yr})"),
        CitationEntry("ieee", "IEEE", ieee, "[1]"),
        CitationEntry("bibtex", "BibTeX (LaTeX)", bibtex, f"\\cite{{statlab_{yr}}}"),
    ]


def format_all_citations(
    *,
    access_date: date | None = None,
    include_access_date: bool = True,
) -> str:
    entries = generate_citations(access_date=access_date, include_access_date=include_access_date)
    return "\n\n".join(f"=== {e.style_name} ===\n{e.reference}\nIn-text: {e.in_text}" for e in entries)
