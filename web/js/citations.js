/**
 * Automatic software citation generator for StatLab (APA 7, MLA 9, Chicago 17, IEEE, BibTeX).
 */

export const STATLAB_META = {
  appName: "StatLab",
  version: "1.0.0",
  author: "Schmole, Torsten",
  repoUrl: "https://github.com/torstens-doge-empire/StatLab",
  websiteUrl: "https://torstens-doge-empire.github.io/StatLab/",
};

const MONTHS_FULL = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];
const MONTHS_ABBR = [
  "Jan.", "Feb.", "Mar.", "Apr.", "May", "June",
  "July", "Aug.", "Sept.", "Oct.", "Nov.", "Dec.",
];
const MONTHS_IEEE = [
  "Jan.", "Feb.", "Mar.", "Apr.", "May", "Jun.",
  "Jul.", "Aug.", "Sep.", "Oct.", "Nov.", "Dec.",
];

function formatAuthor(author) {
  const raw = String(author || "").trim();
  let last = raw;
  let given = "";
  if (raw.includes(",")) {
    const idx = raw.indexOf(",");
    last = raw.slice(0, idx).trim();
    given = raw.slice(idx + 1).trim();
  } else if (raw.includes(" ")) {
    const parts = raw.split(/\s+/);
    last = parts.pop();
    given = parts.join(" ");
  } else {
    return {
      apa: `${raw}.`,
      mla: `${raw}.`,
      chicago: `${raw}.`,
      ieee: raw,
      bibtex: raw,
      last: raw,
    };
  }
  const initials = given
    .split(/\s+/)
    .filter(Boolean)
    .map((tok) => `${tok[0].toUpperCase()}.`)
    .join(" ");
  return {
    apa: initials ? `${last}, ${initials}` : `${last}.`,
    mla: given ? `${last}, ${given}.` : `${last}.`,
    chicago: given ? `${last}, ${given}.` : `${last}.`,
    ieee: `${initials} ${last}`.trim(),
    bibtex: given ? `${last}, ${given}` : last,
    last,
  };
}

export function generateCitations({
  accessDate = new Date(),
  includeAccessDate = true,
  author = STATLAB_META.author,
  appName = STATLAB_META.appName,
  version = STATLAB_META.version,
  repoUrl = STATLAB_META.websiteUrl,
} = {}) {
  const d = accessDate instanceof Date ? accessDate : new Date(accessDate);
  const yr = d.getFullYear();
  const day = d.getDate();
  const mFull = MONTHS_FULL[d.getMonth()];
  const mAbbr = MONTHS_ABBR[d.getMonth()];
  const mIeee = MONTHS_IEEE[d.getMonth()];
  const iso = `${yr}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
  const a = formatAuthor(author);

  const apa = includeAccessDate
    ? `${a.apa} (${yr}). ${appName} (Version ${version}) [Computer software]. Retrieved ${mFull} ${day}, ${yr}, from ${repoUrl}`
    : `${a.apa} (${yr}). ${appName} (Version ${version}) [Computer software]. ${repoUrl}`;

  const mla = includeAccessDate
    ? `${a.mla} ${appName}. Version ${version}, ${yr}, ${repoUrl}. Accessed ${day} ${mAbbr} ${yr}.`
    : `${a.mla} ${appName}. Version ${version}, ${yr}, ${repoUrl}.`;

  const chicago = includeAccessDate
    ? `${a.chicago} ${yr}. ${appName} (version ${version}). Accessed ${mFull} ${day}, ${yr}. ${repoUrl}.`
    : `${a.chicago} ${yr}. ${appName} (version ${version}). ${repoUrl}.`;

  const ieee = includeAccessDate
    ? `${a.ieee}, "${appName}," version ${version}, ${yr}. [Online]. Available: ${repoUrl}. [Accessed: ${mIeee} ${day}, ${yr}].`
    : `${a.ieee}, "${appName}," version ${version}, ${yr}. [Online]. Available: ${repoUrl}.`;

  const bibNote = includeAccessDate ? `,\n  note    = {Accessed: ${iso}}` : "";
  const bibtex =
    `@software{statlab_${yr},\n` +
    `  author  = {${a.bibtex}},\n` +
    `  title   = {{${appName}}: Visual Statistics and Publication Graphing Studio},\n` +
    `  version = {${version}},\n` +
    `  year    = {${yr}},\n` +
    `  url     = {${repoUrl}}${bibNote}\n` +
    `}`;

  return [
    { styleId: "apa", styleName: "APA (7th ed.)", reference: apa, inText: `(${a.last}, ${yr})` },
    { styleId: "mla", styleName: "MLA (9th ed.)", reference: mla, inText: `(${a.last})` },
    { styleId: "chicago", styleName: "Chicago (17th ed.)", reference: chicago, inText: `(${a.last} ${yr})` },
    { styleId: "ieee", styleName: "IEEE", reference: ieee, inText: "[1]" },
    { styleId: "bibtex", styleName: "BibTeX (LaTeX)", reference: bibtex, inText: `\\cite{statlab_${yr}}` },
  ];
}

export function formatAllCitations(opts = {}) {
  return generateCitations(opts)
    .map((e) => `=== ${e.styleName} ===\n${e.reference}\nIn-text: ${e.inText}`)
    .join("\n\n");
}
