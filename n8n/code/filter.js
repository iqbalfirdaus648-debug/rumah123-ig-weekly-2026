// Mode: run once for all items. Input: raw items from the 3 RSS Read nodes (merged).
// Output: ONE item holding the Gemini request body for the selection step + the candidate list.
const K = 3, DAYS = 7, MAX_CANDIDATES = 25;
const strip = (h) => (h || '').replace(/<[^>]+>/g, ' ').replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/\s+/g, ' ').trim();
const norm = (t) => t.toLowerCase().replace(/\s[-|–]\s[^-|–]+$/, '').replace(/[^a-z0-9 ]/g, '').replace(/\s+/g, ' ').trim();
const cutoff = new Date(Date.now() - DAYS * 864e5).toISOString().slice(0, 10);

const seen = new Set();
const candidates = [];
for (const { json: it } of $input.all()) {
  let title = strip(it.title);
  let source = it.creator || '';
  if (title.includes(' - ')) { const i = title.lastIndexOf(' - '); source = source || title.slice(i + 3); title = title.slice(0, i); }
  const published = new Date(it.isoDate || it.pubDate || Date.now()).toISOString().slice(0, 10);
  let text = strip(it.contentSnippet || it.content || '');
  if (text.startsWith(title)) text = text.slice(title.length).replace(/^[\s\-–]+/, '');
  const blob = `${title} ${text}`.toLowerCase();
  const key = norm(title);
  if (!title || seen.has(key) || published < cutoff) continue;
  if (CFG.BLOCKLIST.some((b) => blob.includes(b)) || !CFG.KEYWORDS.some((k) => blob.includes(k))) continue;
  seen.add(key);
  candidates.push({ id: key.split(' ').slice(0, 6).join('-'), title, source: source || 'Google News', published, link: it.link, text: text || title });
}
candidates.sort((a, b) => b.published.localeCompare(a.published));
const top = candidates.slice(0, MAX_CANDIDATES);
if (!top.length) throw new Error('No relevant property news this week - check the RSS nodes.');

const system = SELECT_PROMPT.replace('{k}', String(K));
const user = 'ITEMS:\n' + JSON.stringify(top.map(({ link, ...rest }) => rest));
return [{ json: { candidates: top, body: geminiBody(system, user, 0.2) } }];
