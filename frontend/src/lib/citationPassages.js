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

export function turnPassages(turn) {
  if (turn?.status !== "completed" || turn.generate === false || turn.result?.mode === "原文摘录") return null;
  const retained = turn.result?.stats?.usage?.answer_partial_fallback?.retained_text_chars;
  const text = turn.answer || "";
  return citationPassages(retained == null ? text : Array.from(text).slice(0, retained).join(""), turn.result?.evidence || []);
}
