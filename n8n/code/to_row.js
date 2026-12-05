// Mode: run once for each item. Flattens a post into one row of the content-calendar sheet.
const { story, pick, post, problems, valid, attempts } = $json;
return { json: {
  week: (() => { const d = new Date(); d.setUTCDate(d.getUTCDate() + 4 - (d.getUTCDay() || 7));
    const y = new Date(Date.UTC(d.getUTCFullYear(), 0, 1)); return `${d.getUTCFullYear()}-W${String(Math.ceil(((d - y) / 864e5 + 1) / 7)).padStart(2, '0')}`; })(),
  status: valid ? 'Ready for review' : 'Needs human review',
  audience: pick.audience,
  angle: pick.angle,
  headline: post.headline || '',
  subheadline: post.subheadline || '',
  caption: post.caption || '',
  hashtags: (post.hashtags || []).join(' '),
  image_brief: post.image_brief || '',
  alt_text: post.alt_text || '',
  story_title: story.title,
  story_link: story.link,
  story_source: `${story.source}, ${story.published}`,
  checks: valid ? `passed (${attempts} attempt/s)` : problems.join(' | '),
} };
