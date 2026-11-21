// The text preceding a citation is displayed for comparison, without scoring it.
export function citationPassages(answer, evidence) {
  const allowed = new Set(evidence.map((item) => item.citation));
  const passages = new Map();
  let previous = 0;
  for (const match of answer.matchAll(/```[\s\S]*?(?:```|$)|`[^`\n]*`|(?:\[E\d+\](?:[ \t]*(?=\[E\d+\]))?)+/g)) {
    if (match[0].startsWith("`")) continue;
    const excerpt = answer.slice(previous, match.index).replace(/^[\s。；;，,.]+/, "").trim();
    previous = match.index + match[0].length;
    if (!excerpt) continue;
    for (const id of new Set(match[0].match(/E\d+/g))) {
      if (!allowed.has(id)) continue;
      if (!passages.has(id)) passages.set(id, []);
      passages.get(id).push(excerpt);
    }
  }
  return passages;
}
