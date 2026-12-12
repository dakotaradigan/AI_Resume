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

## Connect GitHub
Needs a Jira site admin and a GitHub org owner (or the repo owner).

1. Install **GitHub for Jira** from the Atlassian Marketplace: https://marketplace.atlassian.com/apps/1219592 (Get it now > pick your site).
2. In Jira: **Apps > Manage your apps > GitHub for Jira > Get started** (or open https://<site>/plugins/servlet/ac/com.github.integration.production/github-post-install-page). Choose **GitHub Cloud**, sign in to GitHub, and **Connect** your org or account. On GitHub, pick **Only select repositories** and add this repo.
3. Turn on auto-moves with Jira Automation: **Project settings > Automation > Create rule**.
   - Trigger **Pull request merged** → action **Transition work item** to **Done**.
   - Optional: trigger **Pull request created** → **Transition work item** to **In Progress**.
   - Turn the rule on.
4. Say "done".

Keys: Jira links a branch, commit, or PR when the issue key (`ABC-12`) is in the branch name, the commit message, or the PR title. Smart commits are optional: a commit message like `ABC-12 #comment fixed retry #done` comments and transitions the issue, but only when the commit email matches a Jira user.

Docs: https://support.atlassian.com/jira-cloud-administration/docs/integrate-with-github-cloud/

## Verify GitHub link
1. `searchJiraIssuesUsingJql` with `project = <project> AND development[pullrequests].all > 0 ORDER BY updated DESC`.
2. Any result → pass (Jira sees PRs). Show one: "ABC-12 shows PR #34."
3. No result but a PR with a key exists: the repo isn't in the app's repo list, the key is only in the PR body (Jira reads branch, commit, and title), or the app's first backfill is still running (it can take a while on big repos). Check again later.
4. If no PR exists yet, say the check will run after the first PR.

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

## Buckets
Labels `now`, `next`, `later` (no setup). If the team plans with versions or epics instead, ask and use those. Set with `editJiraIssue`.

## Roadmap page
A Confluence page, if the site has Confluence: find with `searchConfluenceUsingCql` (`title = "<roadmap_doc>"`), create with `createConfluencePage`, edit with `updateConfluencePage`. No Confluence: keep `ROADMAP.md` in the repo and edit it through a PR.

## Link keyword
Put the key in the PR title and branch name: `ABC-31`. Jira has no closing keyword; the Automation rule moves it on merge.

## Partial link
Mention the key in the PR body only ("Related: ABC-31") and leave it out of the title and branch, or skip the merge rule for this card.
