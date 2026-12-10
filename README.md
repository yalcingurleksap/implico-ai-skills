# Implico SAP - Claude Code plugins

Claude Code plugin marketplace of the Implico SAP Product Delivery team.

| Plugin | What it does |
|---|---|
| [`run-api-test`](plugins/run-api-test/README.md) | OData API tests for OID / OKE from JSON test files (Postman replacement) |
| [`app-analysis`](plugins/app-analysis/README.md) | Read-only analysis of SAP UI5/Fiori BSP apps into a technical specification with diagrams (uses the `run-api-test` profiles) |

`run-api-test` was called `sap-api-test` before version 2.0.0. If you have the old one: `claude plugin uninstall sap-api-test@implico-sap`, then install `run-api-test` as below. Your credentials file stays where it is.

## Install

In the Claude Code terminal app (once per user). Send the two commands **one after the other**; pasted together, the second line becomes part of the URL ("Malformed input to a URL function"):

```
/plugin marketplace add https://github.com/yalcingurleksap/implico-ai-skills.git
```
```
/plugin install run-api-test@implico-sap
```

### VS Code extension

The VS Code extension has no `/plugin` command ("/plugin isn't available in this environment"). Install from the terminal instead. If `claude` is installed as a command:

```bash
claude plugin marketplace add https://github.com/yalcingurleksap/implico-ai-skills.git
claude plugin install run-api-test@implico-sap
```

If not, use the `claude` program that comes with the extension (the folder name contains the extension version):

```bash
# Linux / BAS / macOS
C=$(ls -d ~/.vscode*/extensions/anthropic.claude-code-*/resources/native-binary/claude | tail -1)
"$C" plugin marketplace add https://github.com/yalcingurleksap/implico-ai-skills.git
"$C" plugin install run-api-test@implico-sap
```

```powershell
# Windows (PowerShell)
$C = (Get-ChildItem "$env:USERPROFILE\.vscode\extensions\anthropic.claude-code-*\resources\native-binary\claude.exe" | Select-Object -Last 1).FullName
& $C plugin marketplace add https://github.com/yalcingurleksap/implico-ai-skills.git
& $C plugin install run-api-test@implico-sap
```

Then open a new Claude conversation in VS Code (or reload the window). Check with `plugin list`.

The git URL can be HTTPS (uses your git credentials) or SSH (`git@github.com:yalcingurleksap/implico-ai-skills.git`, key without passphrase prompt).

Update: `claude plugin marketplace update implico-sap` and `claude plugin update run-api-test@implico-sap` (or `"$C" ...` as above), then `/reload-plugins` in an open session or a new conversation in VS Code.

## Enable it for a whole project

Add this to the project's `.claude/settings.json` and commit it. Everyone who opens the project and trusts the folder gets the marketplace; each person installs the plugin once with `claude plugin install run-api-test@implico-sap --scope project`.

```json
{
  "extraKnownMarketplaces": {
    "implico-sap": {
      "source": { "source": "git", "url": "https://github.com/yalcingurleksap/implico-ai-skills.git" }
    }
  },
  "enabledPlugins": {
    "run-api-test@implico-sap": true
  }
}
```

## Develop and test a plugin locally

```bash
claude plugin validate ./plugins/run-api-test
claude plugin validate .
claude --plugin-dir ./plugins/run-api-test        # try it without installing
```

Raise `version` in `plugins/<name>/.claude-plugin/plugin.json` and in `.claude-plugin/marketplace.json` for every release.
