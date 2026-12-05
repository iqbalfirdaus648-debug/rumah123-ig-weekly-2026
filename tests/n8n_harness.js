// Runs the Code nodes from the exported n8n workflow outside n8n, with n8n's globals mocked,
// against the fixture feed and canned Gemini responses. Used by tests/test_n8n_parity.py.
//   node tests/n8n_harness.js <workflow.json> <cases.json>
const fs = require('fs');
const wf = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const cases = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
const node = (name) => wf.nodes.find((n) => n.name === name).parameters.jsCode;

function run(code, { items = [], json = null, refs = {} }) {
  const $input = { all: () => items.map((j) => ({ json: j })), first: () => ({ json: items[0] }) };
  const $ = (name) => ({ first: () => ({ json: refs[name] }), item: { json: refs[name] } });
  return new Function('$input', '$', '$json', code)($input, $, json);
}

// expose validatePost from the lib section of any code node
const lib = node('Validate post').split('// ---- end shared helpers ----')[0];
const validatePost = new Function(lib + '; return validatePost;')();

const out = { validator: cases.validator.map((c) => validatePost(c.post, c.story, c.status)) };

// filter node on RSS-Read-shaped items (dates relative to "now" so the 7-day window holds)
const filtered = run(node('Filter, dedupe & build selection prompt'), { items: cases.rss_items });
out.filter_titles = filtered[0].json.candidates.map((c) => c.title);
out.select_has_k = filtered[0].json.body.systemInstruction.parts[0].text.includes('Pick exactly 3 items');

// parse picks with a canned Gemini selection response
const picks = run(node('Parse picks & build write prompts'), {
  items: [{ candidates: [{ content: { parts: [{ text: JSON.stringify({ picks: [
  ...filtered[0].json.candidates.slice(0, 3).map((c) => ({ id: c.id, audience: 'a', angle: 'b', status: 'final',
    key_facts: [c.text.slice(0, 80), 'angka karangan 99,9 persen'] })),
  { id: 'invented-id', audience: 'x', angle: 'y', status: 'final', key_facts: [] },
] }) }] } }] }],
  refs: { 'Filter, dedupe & build selection prompt': filtered[0].json },
});
out.picks = picks.length;

// validate + revalidate with a canned write response
const v = run(node('Validate post'), {
  json: { candidates: [{ content: { parts: [{ text: '```json\n' + JSON.stringify(cases.write_response) + '\n```' }] } }] },
  refs: { 'Parse picks & build write prompts': cases.write_ctx },
});
out.validate_valid = v.json.valid;
out.validate_problems = v.json.problems;
out.fix_prompt_has_problems = v.json.body.contents[0].parts[0].text.includes('PROBLEMS');
const row = run(node('Format calendar row'), { json: v.json });
out.row_keys = Object.keys(row.json);
console.log(JSON.stringify(out));
