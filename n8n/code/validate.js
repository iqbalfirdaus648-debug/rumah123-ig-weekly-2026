// Mode: run once for each item. Input: Gemini response for one post.
// Output: post + validator result; if invalid, also the Gemini request body for one repair round.
const ctx = $('Parse picks & build write prompts').item.json;
let post, problems;
try {
  post = extractJson(geminiText($json));
  problems = validatePost(post, ctx.story, ctx.pick.status);
} catch (e) {
  post = {}; problems = ['Model did not return valid JSON: ' + e.message];
}
const storyIn = { title: ctx.story.title, source: ctx.story.source, published: ctx.story.published, text: ctx.story.text };
const fixUser = FIX_PROMPT
  .replace('{problems}', problems.map((p) => '- ' + p).join('\n'))
  .replace('{story}', JSON.stringify(storyIn))
  .replace('{previous}', JSON.stringify(post));
return { json: { story: ctx.story, pick: ctx.pick, post, problems, valid: problems.length === 0, attempts: 1,
  body: geminiBody(WRITE_PROMPT, fixUser, 0.3) } };
