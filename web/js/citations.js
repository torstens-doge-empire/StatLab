/**
 * Automatic software citation generator for StatLab (APA 7, MLA 9, Chicago 17, IEEE, BibTeX).
 */

export const STATLAB_META = {
  appName: "StatLab",
  version: "1.0.0",
  author: "torstens-doge-empire",
  repoUrl: "https://github.com/torstens-doge-empire/StatLab",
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

export function generateCitations({
  accessDate = new Date(),
  includeAccessDate = true,
  author = STATLAB_META.author,
  appName = STATLAB_META.appName,
  version = STATLAB_META.version,
  repoUrl = STATLAB_META.repoUrl,
} = {}) {
  const d = accessDate instanceof Date ? accessDate : new Date(accessDate);
  const yr = d.getFullYear();
  const day = d.getDate();
  const mFull = MONTHS_FULL[d.getMonth()];
  const mAbbr = MONTHS_ABBR[d.getMonth()];
  const mIeee = MONTHS_IEEE[d.getMonth()];
  const iso = `${yr}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`;

  const apa = includeAccessDate
    ? `${author}. (${yr}). ${appName} (Version ${version}) [Computer software]. GitHub. Retrieved ${mFull} ${day}, ${yr}, from ${repoUrl}`
    : `${author}. (${yr}). ${appName} (Version ${version}) [Computer software]. GitHub. ${repoUrl}`;

  const mla = includeAccessDate
    ? `${author}. ${appName}. Version ${version}, GitHub, ${yr}, ${repoUrl}. Accessed ${day} ${mAbbr} ${yr}.`
    : `${author}. ${appName}. Version ${version}, GitHub, ${yr}, ${repoUrl}.`;

  const chicago = includeAccessDate
    ? `${author}. ${yr}. ${appName} (version ${version}). GitHub. Accessed ${mFull} ${day}, ${yr}. ${repoUrl}.`
    : `${author}. ${yr}. ${appName} (version ${version}). GitHub. ${repoUrl}.`;

  const ieee = includeAccessDate
    ? `${author}, "${appName}," version ${version}, ${yr}. [Online]. Available: ${repoUrl}. [Accessed: ${mIeee} ${day}, ${yr}].`
    : `${author}, "${appName}," version ${version}, ${yr}. [Online]. Available: ${repoUrl}.`;

  const bibNote = includeAccessDate ? `,\n  note    = {Accessed: ${iso}}` : "";
  const bibtex =
    `@software{statlab_${yr},\n` +
    `  author  = {${author}},\n` +
    `  title   = {{${appName}}: Visual Statistics and Publication Graphing Studio},\n` +
    `  version = {${version}},\n` +
    `  year    = {${yr}},\n` +
    `  url     = {${repoUrl}}${bibNote}\n` +
    `}`;

  return [
    { styleId: "apa", styleName: "APA (7th ed.)", reference: apa, inText: `(${author}, ${yr})` },
    { styleId: "mla", styleName: "MLA (9th ed.)", reference: mla, inText: `(${author})` },
    { styleId: "chicago", styleName: "Chicago (17th ed.)", reference: chicago, inText: `(${author} ${yr})` },
    { styleId: "ieee", styleName: "IEEE", reference: ieee, inText: "[1]" },
    { styleId: "bibtex", styleName: "BibTeX (LaTeX)", reference: bibtex, inText: `\\cite{statlab_${yr}}` },
  ];
}

export function formatAllCitations(opts = {}) {
  return generateCitations(opts)
    .map((e) => `=== ${e.styleName} ===\n${e.reference}\nIn-text: ${e.inText}`)
    .join("\n\n");
}
