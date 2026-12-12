---
name: board-sync
description: Keep a Linear or Jira board in sync with a coding session. Captures ideas as cards (after asking), groups them by area, links PRs to the cards they finish, and flags cards that fell behind the code. Use when the user voices an idea ("we should also", "later", /idea), starts work on a card, is about to open a PR, asks about the board (/ideas, /board-sync), or has no board set up yet. Also imports open items from roadmap and plan docs in the repo.
---

# Board sync

Keep the user's board (Linear or Jira) up to date while they code: new ideas become cards, PRs link to the cards they finish, and stale cards get flagged. Ask before you change anything on the board.

## Setup

Read `.board-sync.yml` at the repo root. If it is missing, or the tracker isn't connected, or the user types `/board-sync setup`, follow `setup.md`. It connects the tracker, picks (or creates) the board for this repo, and writes the config.

Then read the tracker file that matches `tracker:`:
- `linear` → `trackers/linear.md`
- `jira` → `trackers/jira.md`

That file says which tool to call for each step below (find, create, comment, list). This file says *what* to do. The tracker file says *how*.

If a tracker call fails because the MCP server is not connected, go to `setup.md` step 2. Never fake cards in a local file.

## 1. Spot an idea

An idea is a change the user wants but is not asking you to do now. Signs:
- "we should also...", "later...", "one day...", "note that...", "it would be nice if..."
- `/idea <text>`
- A follow-up you noticed while working that the user agreed with

Do not capture: the task you are doing now, questions, or things the user rejected.

## 2. Ask first

Before you create a card, ask in one short message:

> Add to <tracker>? **<title>** · Area: <area> · "Done when: <one line>"  (yes / edit / no)

- Pick the Area from `areas`. If none fit, say so and suggest one.
- Keep the title short, verb first.
- If you have several ideas, ask once with a numbered list.
- Then go back to the current task. Do not wait idly; keep working and handle the answer when it comes.

## 3. Check for duplicates

Before creating, search open cards in the team for the same idea (title and description keywords).
- Match found: say "Already tracked as ENG-24" and offer to add a comment instead.

## 4. Create the card

On "yes", create it:
- Use the tracker file's **Create** step: backlog status, the Area, and the idea label.
- Description: one or two plain sentences, a **Done when** line, and **Captured from**: the file or topic you were on.

Reply with one line: `Created <ID>: <title>` and the link.

## 5. Start work on a card

When the user asks you to build a tracked card:
- Use a branch name with the card ID, for example `dak-31-short-title` or `ABC-31-short-title`.
- Put the card ID in the PR title, and the tracker file's **Link keyword** line in the PR body.

The tracker's own GitHub integration then moves the card (see the tracker file). Do not move cards by hand when that integration is on.

After the first PR in a repo, check the card a few minutes later. If it shows no linked PR, the integration is off for this repo: run the tracker file's **Connect GitHub** and **Verify GitHub link** steps (setup.md step 5), and offer to move cards by hand (**Move** step) until it is on.

## 6. Match a PR to cards

Before opening a PR:
1. List open cards in the same Area(s) as the change.
2. If the diff clearly does what another card's "Done when" says, ask:
   > This PR also looks like it covers ENG-24 (<title>). Link it? (yes / no)
3. Only add the link on "yes". If it covers only part of a card, use the tracker file's **Partial link** form so the card does not close.

## 7. Review ideas

On `/ideas` or "show my ideas": list open cards with the idea label, grouped by Area, oldest first. Offer per card: promote (remove the Idea label, set priority), merge into another card, or cancel.

## 8. Import planning docs

On `/board-sync import`, or when setup finds planning docs: follow `import.md`. It finds roadmaps, plans, and TODO lists in the repo and offers their open items as cards.

## 9. Sync check

On `/board-sync` or "is my board up to date?":
1. Read recent merged work: `git log --merges --since="14 days ago" --oneline` on the default branch (or the merged PR list, if a GitHub tool is available).
2. List open cards in the project.
3. Report, in a short list:
   - merged work whose title or diff matches an open card that is not Done,
   - cards In Progress with no branch or PR activity in 14 days.
4. For each, offer one fix (link, move, or comment). Only act on "yes".

## 10. Roadmap memory

The board shows *where things are*. The roadmap page remembers *why and in what order*.

- Use three buckets: **Now**, **Next**, **Later** (tracker file's **Buckets**). New idea cards go to Later unless the user says otherwise.
- Keep one roadmap page (`roadmap_doc` in the config; tracker file's **Roadmap page**). It lists each bucket's cards with one line of why, a **Shipped recently** list, and a **Decisions** list with dates.
- Update the page (after a yes, in one line: "Update the roadmap?") when a card is created, finished, dropped, or moves bucket, and when the user makes a product decision.
- On "where am I?" or `/board-sync status`: read the page and the board, and answer in five lines or fewer: Now, what just shipped, what's blocked, ideas waiting for review, and drift found by the sync check.

## Rules

- Never create, close, or cancel a card without a yes from the user.
- One Area per card.
- Write titles and descriptions in plain, short English.
- If the tracker call fails, say so in one line and keep coding.
