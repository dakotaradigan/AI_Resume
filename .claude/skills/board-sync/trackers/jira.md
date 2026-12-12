# Jira

Tools come from the Atlassian MCP server (https://mcp.atlassian.com/v2/mcp). Names below are the tool names it exposes.

## Who am I
`atlassianUserInfo`, then `getAccessibleAtlassianResources` for the site list. Works → connected. Several sites → ask which one.

## List boards
`getVisibleJiraProjects` for the site. Show each project's key and name. A Jira "board" here means a project.

## Create board
Atlassian MCP can't create Jira projects. Tell the user: in Jira, Projects > Create project > Scrum or Kanban, then give its key. Wait for the key.

## Save to config
`jira.site` = site URL, `jira.project` = project key. Ask for `jira.issue_type` from `getJiraProjectIssueTypesMetadata` (suggest Task).

## One-time setup
- `getAccessibleAtlassianResources` to get the `cloudId` for `jira.site`. Use it on every call.
- Areas: with `area_field: labels`, nothing to create (Jira makes labels on first use). With `area_field: components`, a project admin must create one component per Area first.
- Tell the user to connect GitHub once: install the "GitHub for Jira" app, then add a Jira Automation rule: trigger "Pull request merged" → action "Transition issue" to Done. Optional second rule: "Pull request created" → In Progress.

## Find (duplicates)
`searchJiraIssuesUsingJql` with
`project = <project> AND statusCategory != Done AND text ~ "<key words>"`.

## Create
`createJiraIssue` with `projectKey`, `issueTypeName: <issue_type>`, `summary`, `description`, and
- `labels: [<area>, <idea_label>]` when `area_field: labels`, or
- `labels: [<idea_label>]` plus `components: [<area>]` when `area_field: components`.
The result has the key (like ABC-31). Branch name: `ABC-31-short-title`.

## Comment
`addCommentToJiraIssue` with the issue key and the text.

## List ideas
`searchJiraIssuesUsingJql` with `project = <project> AND labels = "<idea_label>" AND statusCategory != Done ORDER BY created ASC`. Group by Area.

## Promote / merge / cancel
- Promote: `editJiraIssue` to remove the idea label and set priority.
- Merge: `createIssueLink` with type "Duplicate", then cancel the duplicate.
- Cancel: `getTransitionsForJiraIssue`, then `transitionJiraIssue` to the canceled or won't-do status.

## Move (only for a sync-check fix)
`getTransitionsForJiraIssue`, then `transitionJiraIssue` to the target status.

## Link keyword
Put the key in the PR title and branch name: `ABC-31`. Jira has no closing keyword; the Automation rule moves it on merge.

## Partial link
Mention the key in the PR body only ("Related: ABC-31") and leave it out of the title and branch, or skip the merge rule for this card.
