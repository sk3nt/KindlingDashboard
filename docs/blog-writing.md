# How to write a Kindling blog post

For any agent asked to "write a blog post". Posts are stories told from the reports and the repos, not a dev log. Read one finished post first (`content/blog/comfyui-tileable-textures.json` is the current model). Fields and body types are documented at the top of `tools/build_blog.py`; this file is the process and the traps.

## 1. Before you write
1. `git pull --ff-only` in the dashboard, engine and game repos. Stop and ask if a pull is not a fast-forward.
2. Collect evidence: the reports (`reports/*.md` in the engine repo), the code, real numbers and real images. Every claim in the post traces to one of them. If a number is in two reports and they disagree, measure it again or say both and name the gap in the post.
3. Pick the author: the persona who owns the work. The id must be on `content/engine/team.html` (steven, ingrid, wilma, daniel, leo, lena, clara, alva, per, pia, sven, vera, bengt, rasmus, viktor, nora, axel, greta, astrid, tor, albin, tilda, theo, nils). Default Ingrid. Do not name someone who is not on that page in the byline; mention them in the text only if the source does, and flag it to Steven.
4. One story per post, told in order: setting, the problem, what we tried, the turning points, where it stands, what it means for a studio of 10 to 20. A dead end is its own post (`kind: "dead-end"`).

## 2. The file: `content/blog/<slug>.json`
Required: `title`, `date` (YYYY-MM-DD), `seq` (order within the day), `date_source` (which reports the date comes from, and what is not pushed), `kind` (`story` | `dead-end`), `stage` (research, look-development, pre-production, prototype, production, validation, tooling), `areas` (look, light, vfx, characters, faces, anim, env, world, design, narrative, audio, previs, techart, engine), `author`, `asked`, `objective`, `card`, `cover`, `cover_alt`, `cover_caption`, `lede`, `body`, `learnings`, `licences`, `sources`, `see`. Optional: `video`, `hero_video` as `{"src","poster"}`.
- `asked`: what Steven asked for, in the author's voice, paraphrased. Never a pasted chat line, never a time.
- `objective`: why it matters to the project's question.
- `lede`: the finding, in two or three sentences. Not a teaser.
- `body` items: a string is a paragraph; `{"h","id"}` a section; `{"fig":[src,alt,caption]}` one large image; `{"chart":{...}}`, `{"flow":{...}}`, `{"callout":{"id","title","body"}}`, `{"video":[mp4,poster,alt,caption]}`, `{"block":name}`, `{"rounds":{...}}`. There is no table type: use a chart, a flow or prose.
- `learnings`: 3 to 6 short lines a studio could act on.
- `licences`: `[item, text]` for every tool, data set, model or generated asset in the post, with the real terms.
- `sources`: lines start with `engine repo:` or `game repo:` and list paths that exist **on pushed main**. The checker verifies them. An unpushed file, a branch-only file or a removed report goes in the prose instead (say "on branch X, not merged").
- `see`: `[title, path]` links to related posts.

## 3. Voice
- Plain, specific, measured. Numbers with units, and say how they were measured.
- State what worked, what did not, and what is still unknown. Mark confidence when it is estimated.
- No selling words, no "game-changing", no emoji. Sentence case headings.
- Paraphrase sources. A quote from a person is attributed to them, short, and checked with Steven if it names someone.
- Say what was not verified (for example "pages not checked in a browser").

## 4. Images and charts
- Every figure is a real output: a screenshot, a render, a graph from the data. Draw charts from the numbers in the post (matplotlib, saved as webp).
- Card: 1280x720 (16:9). Figures: about 1600 to 1800 px wide, one per row, webp, in `img/blog/`. The lightbox opens `<name>-full.webp` if it exists, otherwise the figure itself, so add a `-full` twin only when the figure is downscaled. Every figure needs alt text that describes what is in the picture, not "chart".
- Captions start with a bold lead: `<b>The sand graph.</b> ...`.
- Never put a copyrighted image, a real person's photo or a licensed asset in a post.

## 5. Build and check (Python 3.12 or newer, with pillow and numpy)
```
cd D:\AIGameDev\KindlingDashboard
py -3.13 tools\build_blog.py D:\UnityProjects\KindlingDiscovery D:\AIGameDev\Kindling
py -3.13 tools\check_site.py D:\UnityProjects\KindlingDiscovery D:\AIGameDev\Kindling
```
`check_site.py` must end `OK` with 0 missing source paths. Then open the post in the browser at 1400 px and 390 px and read it. Do not call a post done from the checker alone.

## 6. Traps (all met in practice)
- In the cloud, `build_all.py` fails on Git LFS pointer images. Run only the steps you need, and **revert** `dev-dashboard.html`, `index.html` and `shared/dev-summary.json` before committing, or you overwrite the PC's newer versions.
- Engine reports get removed or renamed. Re-run the checker just before you commit.
- Old blog URLs must keep forwarding (`shared/blog-forwards.json`). Never rename a slug without adding the forward.
- Writing to `content/blog/` and `img/blog/` only. Never edit the engine or game repos from this task.

## 7. Delivering
- Chat integrator: commit and push to `main` of the dashboard repo only when Steven says push.
- Agent on Steven's PC: leave the changes uncommitted for Steven (dashboard CLAUDE.md). Report: slug, sources used, anything unverified, anything that names a person.
