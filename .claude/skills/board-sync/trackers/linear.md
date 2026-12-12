# Linear

Tools come from the Linear MCP server (https://mcp.linear.app). Names below are the tool names it exposes.

## Who am I
`whoami`. Works → connected. Tool missing → not connected.

## List boards
`list_teams`, then `list_projects` (add `team` if there are several teams). A board is a team + project pair. Show each project's name, team key, and summary. A team with no projects can be a board on its own.

## Create board
`save_project` with `name`, `addTeams: [<team key>]`, `lead: "me"`, and a one-line `summary`. Add the repo URL with `links`. Linear MCP can't create a team: if the workspace has no team, tell the user to create one in Linear (Settings > Teams) and wait.

## Save to config
`linear.team` = team key, `linear.project` = project name.

## One-time setup
- `list_issue_labels` for the team. For each Area missing, ask the user, then `save_issue_label` (a label group named `Area` with the areas inside it works well). Create the `idea_label` the same way.

## Connect GitHub
Needs a Linear admin and a GitHub org owner (or the repo owner, for a personal account). `<workspace>` is the URL slug from `whoami` (`workspace.url`).

1. Open https://linear.app/<workspace>/settings/integrations/github and click **Connect** (or **Enable**).
2. GitHub asks where to install the Linear app. Pick the account or org, then choose **Only select repositories** and add this repo. Click **Install**.
3. Back in Linear, on the same page, connect your personal GitHub account too (so PRs are linked to you).
4. Open https://linear.app/<workspace>/settings/teams/<TEAM>/workflow (team settings > Workflows & automations). Under **Pull request automations**, set:
   - On PR open (or draft PR open): **In Progress**
   - On PR merge: **Done**
5. Say "done".

Branch names: Linear links a PR when the card ID is in the branch name, the PR title, or the PR body (`Fixes DAK-12`, `Closes DAK-12`; `Part of DAK-12` links without closing). Each card's `gitBranchName` already has the ID.

## Verify GitHub link
1. Find a PR in this repo whose branch, title, or body has a card ID (for example, from `git log --merges`, or one the agent just opened).
2. `get_issue` for that card with fields `attachments, status`. A linked PR shows up as an attachment with a github.com/.../pull/... URL.
3. Linked → the GitHub link works. Then check the status:
   - The card moved (In Progress for an open PR, Done for a merged one) → pass.
   - Linked but not moved → the PR automations in step 4 of **Connect GitHub** are off, or the PR was opened before the install (automations fire on PR events, not on a late link). Ask the user to check step 4; the next PR event (merge) confirms it.
   Not linked:
   - The PR is older than the install: edit the PR description (add and remove a space). Linear re-reads it within a minute. Check again.
   - Still nothing: the repo is not in the Linear app's repo list (GitHub > Settings > Applications > Linear > Configure), or the ID's team prefix doesn't match.
4. If no PR exists yet, say the check will run after the first PR (see SKILL.md step 5).

## Find (duplicates)
`list_issues` with `team`, `query` = key words from the title, and leave out completed and canceled cards.

## Create
`save_issue` with `team`, `project` (if set), `title`, `description`, `state: "Backlog"`, `labels: [<area>, <idea_label>]`.
The result has `id` (like ENG-31), `url`, and `gitBranchName`. Use `gitBranchName` as the branch name when work starts.

## Comment
`save_comment` with the issue ID and the text.

## List ideas
`list_issues` with `team`, `label: <idea_label>`, and fields `title, status, labels, createdAt`. Group by the Area label.

## Promote / merge / cancel
- Promote: `save_issue` with `removeLabels: [<idea_label>]` and a `priority`.
- Merge: `save_issue` with `duplicateOf: <other ID>`.
- Cancel: `save_issue` with `state: "Canceled"`.

## Move (only for a sync-check fix)
`save_issue` with `id` and `state` (for example "Done").

## Buckets
Project milestones named Now, Next, Later. Create with `save_milestone` (`project`, `name`) if missing, after a yes. Set a card's bucket with `save_issue` `milestone`.

## Roadmap page
A Linear document in the project. Find it with `list_documents` (`project`, `query: <roadmap_doc>`). Create with `save_document` (`project`, `title`). Edit with `save_document` `id` + `patch`, so the user's own edits stay.

## Link keyword
PR body: `Fixes ENG-31` (closes the card on merge).

## Partial link
PR body: `Part of ENG-31` (links without closing).
