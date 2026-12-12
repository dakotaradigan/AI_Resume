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
- Tell the user to connect GitHub once: Linear Settings > Integrations > GitHub, then team Settings > Workflows & automations (PR opened → In Progress, PR merged → Done).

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

## Link keyword
PR body: `Fixes ENG-31` (closes the card on merge).

## Partial link
PR body: `Part of ENG-31` (links without closing).
