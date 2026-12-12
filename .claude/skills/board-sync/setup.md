# First-run setup

Run this when `.board-sync.yml` is missing, when the user types `/board-sync setup`, or when a tracker call fails because nothing is connected. Ask one question at a time. Do not create anything without a yes.

## Step 1. Pick the tracker

If `.board-sync.yml` names a tracker, use it. Otherwise ask:

> Which board do you use for this repo: Linear, Jira, or none yet?

## Step 2. Check the connection

Call the tracker file's **Who am I** step.

- **It works:** go to step 3.
- **The tools are missing:** the MCP server is not connected. Tell the user how, in one short message, then stop and wait:
  - Linear: add the Linear MCP server (https://mcp.linear.app/mcp) in your agent's MCP settings and sign in.
  - Jira: add the Atlassian MCP server (https://mcp.atlassian.com/v2/mcp) and sign in.
  - Point them to their agent's docs for where MCP servers go (Claude Code: `claude mcp add`; Codex: `~/.codex/config.toml`; VS Code: `.vscode/mcp.json`).
- **"None yet":** suggest Linear for a personal project (free, fast to set up) and Jira if their team already uses it. Once they pick, give the connect steps above.

## Step 3. Pick the board for this repo

Call the tracker file's **List boards** step. Then:

- **No boards:** offer to create one, named after the repo:
  > You have no boards yet. Create "<repo name>" in <tracker>? (yes / other name / no)
  On yes, call **Create board**. If the tracker can't create one through MCP, give the user the steps from the tracker file and wait.
- **One board:** confirm it:
  > Use "<board>" for this repo? (yes / pick another / create new)
- **Several boards:** list them with numbers and any hint that fits the repo (same name, repo link in the description, recent cards that mention repo files). Mark your best guess:
  > Which board is this repo's?
  > 1. AI Resume  ← looks like this repo (name match)
  > 2. BenAI_V2
  > 3. Create a new one

## Step 4. Pick the Areas

Read the board's existing labels (tracker file's **One-time setup**). Suggest Areas from three places, in order:
1. labels the board already has,
2. the repo's top-level folders and README sections,
3. headings in planning docs (see `import.md`).

Ask the user to confirm or edit the list. Keep it to 3–7 Areas. Create missing labels only after a yes.

## Step 5. Save the config

Write `.board-sync.yml` at the repo root with the answers (see `config.example.yml`). Tell the user to commit it, so teammates and other agents use the same board.

## Step 6. Offer the next steps

In one message:
- Offer to import planning docs (`import.md`): "I found ROADMAP.md and 2 more planning docs. Want me to turn their open items into cards?"
- Remind them to turn on the tracker's GitHub link once (tracker file's **One-time setup**).
