// Mode: run once for all items. Input: Gemini response for the selection step.
// Output: one item per picked story, each carrying the Gemini request body for the writing step.
const res = extractJson(geminiText($input.first().json));
const candidates = $('Filter, dedupe & build selection prompt').first().json.candidates;
const byId = Object.fromEntries(candidates.map((c) => [c.id, c]));
const out = [];
for (const p of res.picks || []) {
  const story = byId[p.id];
  if (!story) continue;                                   // model invented an id
  const src = story.title + '\n' + story.text;
  p.key_facts = (p.key_facts || []).filter((f) => numbersNotInSource(f, src).length === 0);  // drop ungrounded facts
  const brief = { audience: p.audience, angle: p.angle, status: p.status, key_facts: p.key_facts };
  const storyIn = { title: story.title, source: story.source, published: story.published, text: story.text };
  const user = 'STORY:\n' + JSON.stringify(storyIn) + '\n\nBRIEF:\n' + JSON.stringify(brief);
  out.push({ json: { story, pick: p, body: geminiBody(WRITE_PROMPT, user, 0.8) } });
}
if (!out.length) throw new Error('Selector returned no usable picks: ' + JSON.stringify(res).slice(0, 300));
return out;
