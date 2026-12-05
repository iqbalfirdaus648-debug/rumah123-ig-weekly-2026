// Mode: run once for each item. Input: Gemini response for the repair round.
const prev = $('Validate post').item.json;
let post, problems;
try {
  post = extractJson(geminiText($json));
  problems = validatePost(post, prev.story, prev.pick.status);
} catch (e) {
  post = prev.post; problems = ['Repair round did not return valid JSON: ' + e.message];
}
return { json: { story: prev.story, pick: prev.pick, post, problems, valid: problems.length === 0, attempts: 2 } };
