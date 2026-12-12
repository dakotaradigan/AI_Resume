# Import planning docs

Run this on `/board-sync import`, or after setup when planning docs exist. The goal: open work written in the repo also lives on the board, once.

## Step 1. Find planning docs

Search the repo (skip `node_modules`, `vendor`, `.git`, build output, and third-party or example folders):

- By name: `ROADMAP*`, `TODO*`, `PLAN*`, `BACKLOG*`, `NEXT*`, `IDEAS*`, `CHANGELOG*` (only an "Unreleased" section), `docs/**/plan*`, `docs/**/roadmap*`, `docs/adr/**`, `*.plan.md`.
- By heading inside any Markdown file: "Next steps", "Roadmap", "TODO", "Future work", "Backlog", "Open questions", "Known issues", "Not yet built".
- Unchecked task lists: lines starting with `- [ ]`. Skip checklists in reference or how-to docs (framework guides, templates, copied docs); they describe a method, not this repo's open work.
- Code comments: `TODO`, `FIXME`, `HACK` (only list them in a group; most are too small for a card).

Show what you found before reading deeply:

> I found 3 planning docs: evals/APP_EVAL_PLAN.md (5 next steps), docs/security.md (1 open item), and 14 TODO comments. Go through them?

## Step 2. Turn each item into a draft card

For each open item:
- **Skip** items marked done, fixed, closed, or struck through, and items already shipped. Check `git log` for a matching commit or PR title, and look in the code for the thing the item asks for (a file, function, or check with that name).
- **Check for duplicates** on the board (tracker file's **Find** step). Mark matches as "already tracked as ID".
- **Draft** a title (short, verb first), an Area, a "Done when" line, and **Source**: `path/to/file.md` plus the heading.
- If the doc is old or the item may be done already, say so in the draft ("status unclear").

## Step 3. Ask once, as a list

> Here are 6 items not on the board yet:
> 1. Add a pre-ship eval gate to CI · Evals · from evals/APP_EVAL_PLAN.md
> 2. Grade MCP replies like web replies · MCP · from AGENTS.md
> ...
> Already tracked: DAK-23, DAK-24.
> Create all, pick numbers (for example "1, 2, 5"), or none?

Create only what the user picks. Use the normal **Create** step, with the `idea_label` left off: these are planned work, not new ideas. Put the source path in the description.

## Step 4. Leave a trail

Offer (do not do it without a yes) to add the card ID next to each imported item in the doc, for example `- Add eval gate (DAK-21)`. That way the doc and the board point to each other, and the next import skips it.
