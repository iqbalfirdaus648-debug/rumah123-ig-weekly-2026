// ---- shared helpers (injected at the top of every Code node by scripts/build_n8n.py) ----
// JS port of src/ig_generator/validate.py. Keep the two in sync; tests/test_n8n_parity.py checks it.
const CFG = {
  MAX_WORDS: 160, HOOK_MAX_WORDS: 12, HASHTAG_MIN: 5, HASHTAG_MAX: 6, REQUIRED_HASHTAG: '#Rumah123',
  BANNED: ['komen di bawah ya', 'menurut kamu gimana', 'setuju?', 'dijamin', 'pasti acc', 'auto acc', '100%',
    'solusi', 'optimalkan', 'wujudkan', 'biaya tersembunyi', 'hidden cost', 'jangan sampai menyesal', 'buruan'],
  REQUIRED: ['Catatan:', 'Jawab A atau B', 'Kalau berguna', 'Sumber:'],
  KEYWORDS: ['kpr', 'properti', 'rumah', 'perumahan', 'apartemen', 'hunian', 'rusun', 'flpp', 'tapera', 'bphtb',
    'ppn dtp', 'developer', 'pengembang', 'sewa', 'kontrakan', 'tanah', 'suku bunga', 'uang muka', 'dp 0'],
  BLOCKLIST: ['tewas', 'meninggal', 'korban', 'kebakaran', 'banjir', 'longsor', 'gempa', 'pembunuhan', 'korupsi',
    'tersangka', 'ditangkap', 'penipuan', 'sengketa'],
};
const NUM_RE = /(?<![A-Za-z0-9])\d+(?:[.,]\d+)*(?![A-Za-z0-9])/g;
const RP_RE = /\bRp\.?(?=\d)/gi;
const EMOJI_RE = /[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{1F000}-\u{1F2FF}\u{2B00}-\u{2BFF}]/gu;
const NOT_FINAL_RE = /\b(rencana\w*|digodok|menggodok|belum final|usulan|wacana|dibahas|pembahasan|akan|masih disusun|belum berlaku)\b/i;

const wordCount = (t) => ((t || '').match(/[\w#@%/.,'-]+/g) || []).length;
const numVariants = (n) => new Set([n, n.replace(/,/g, '.'), n.replace(/\./g, ','), n.replace(/[.,]/g, '')]);

function numbersNotInSource(text, source) {
  text = (text || '').replace(RP_RE, 'Rp '); source = (source || '').replace(RP_RE, 'Rp ');
  const src = new Set();
  for (const n of source.match(NUM_RE) || []) for (const v of numVariants(n)) src.add(v);
  const missing = new Set();
  for (const n of text.match(NUM_RE) || []) if (![...numVariants(n)].some((v) => src.has(v))) missing.add(n);
  return [...missing].sort();
}

function validatePost(post, story, status) {
  const P = [];
  const caption = (post.caption || '').trim();
  if (!caption) return ['Caption is empty.'];
  const lines = caption.split('\n');
  const hook = (post.hook || lines[0]).trim();
  const body = lines.filter((l) => !l.trim().startsWith('Sumber:')).join('\n');
  const sourceLine = (lines.filter((l) => l.trim().startsWith('Sumber:')).pop() || '').trim();
  const low = caption.toLowerCase();
  const tags = post.hashtags || [];

  if (lines[0].trim() !== hook) P.push('The `hook` field must be exactly the first line of the caption.');
  if (wordCount(hook) > CFG.HOOK_MAX_WORDS) P.push(`Hook has ${wordCount(hook)} words; max is ${CFG.HOOK_MAX_WORDS}.`);
  const n = wordCount(body);
  if (n > CFG.MAX_WORDS) P.push(`Caption has ${n} words (excluding hashtags and source line); max is ${CFG.MAX_WORDS}. Shorten it.`);
  for (const m of CFG.REQUIRED) if (!low.includes(m.toLowerCase())) P.push(`Missing required element "${m}".`);
  if (!/^\s*A\./m.test(caption) || !/^\s*B\./m.test(caption)) P.push('Comment trigger must have one line starting "A." and one starting "B.".');
  if (!caption.includes('\n\n')) P.push('Sections must be separated by blank lines.');
  if (caption.includes('#')) P.push('Hashtags must be in the `hashtags` list, not inside the caption.');
  const cta = lines.find((l) => l.trim().toLowerCase().startsWith('kalau berguna')) || '';
  if (cta && wordCount(cta) > 25) P.push(`CTA has ${wordCount(cta)} words; max is 25.`);
  for (const b of CFG.BANNED) if (low.includes(b)) P.push(`Banned phrase used: "${b}".`);
  if ((hook.match(EMOJI_RE) || []).length > 2) P.push('Hook has more than 2 emoji.');
  if ((caption.match(EMOJI_RE) || []).length > 12) P.push('Too many emoji overall (max 12).');
  if (tags.length < CFG.HASHTAG_MIN || tags.length > CFG.HASHTAG_MAX) P.push(`Use ${CFG.HASHTAG_MIN}-${CFG.HASHTAG_MAX} hashtags (got ${tags.length}).`);
  if (!tags.includes(CFG.REQUIRED_HASHTAG)) P.push(`Hashtags must include ${CFG.REQUIRED_HASHTAG}.`);
  const src = `${story.title || ''}\n${story.text || ''}`;
  for (const [field, txt] of [['caption', body], ['headline', post.headline], ['subheadline', post.subheadline]]) {
    const miss = numbersNotInSource(txt, src);
    if (miss.length) P.push(`${field}: these numbers do not appear in the story text: [${miss.map((m) => `'${m}'`).join(', ')}]. Remove them or use the exact figure from the story.`);
  }
  if (sourceLine && story.published) {
    const [y, mo, d] = story.published.split('-');
    if (!sourceLine.includes(`${d}/${mo}/${y}`)) P.push(`Source line must contain the published date "${d}/${mo}/${y}".`);
    if (story.source && !sourceLine.toLowerCase().includes(story.source.toLowerCase().split(' ')[0]))
      P.push(`Source line must name the outlet "${story.source}".`);
  }
  if (['planned', 'proposal'].includes(status) && !NOT_FINAL_RE.test(caption))
    P.push('This story is not final yet (planned/proposal). Say so clearly, e.g. "masih digodok" or "rencananya".');
  if (wordCount(post.headline) > 7) P.push('headline must be max 7 words.');
  if (wordCount(post.subheadline) > 12) P.push('subheadline must be max 12 words.');
  for (const f of ['headline', 'subheadline', 'image_brief', 'alt_text']) if (!post[f]) P.push(`Missing field \`${f}\`.`);
  return P;
}

function extractJson(text) {
  text = (text || '').trim().replace(/^```(?:json)?\s*|\s*```$/g, '');
  try { return JSON.parse(text); } catch (e) {
    const s = text.indexOf('{'), t = text.lastIndexOf('}');
    if (s !== -1 && t > s) return JSON.parse(text.slice(s, t + 1));
    throw e;
  }
}

function geminiText(resp) {
  return ((((resp.candidates || [])[0] || {}).content || {}).parts || []).map((p) => p.text || '').join('');
}

function geminiBody(system, user, temperature) {
  return {
    systemInstruction: { parts: [{ text: system }] },
    contents: [{ role: 'user', parts: [{ text: user }] }],
    generationConfig: { temperature, responseMimeType: 'application/json' },
  };
}
// ---- end shared helpers ----
