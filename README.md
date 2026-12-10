# Implico SAP - Claude Code plugins

Claude Code plugin marketplace of the Implico SAP Product Delivery team.

| Plugin | What it does |
|---|---|
| [`sap-api-test`](plugins/sap-api-test/README.md) | OData API tests for OID / OKE from JSON test files (Postman replacement) |
| [`app-analysis`](plugins/app-analysis/README.md) | Read-only analysis of SAP UI5/Fiori BSP apps into a technical specification with diagrams (uses the `sap-api-test` profiles) |

## Install

In the Claude Code terminal app (once per user). Send the two commands **one after the other**; pasted together, the second line becomes part of the URL ("Malformed input to a URL function"):

```
/plugin marketplace add https://github.com/yalcingurleksap/implico-ai-skills.git
```
```
/plugin install sap-api-test@implico-sap
```

### VS Code extension

The VS Code extension has no `/plugin` command ("/plugin isn't available in this environment"). Install from the terminal instead. If `claude` is installed as a command:

```bash
claude plugin marketplace add https://github.com/yalcingurleksap/implico-ai-skills.git
claude plugin install sap-api-test@implico-sap
```

If not, use the `claude` program that comes with the extension (the folder name contains the extension version):

```bash
# Linux / BAS / macOS
C=$(ls -d ~/.vscode*/extensions/anthropic.claude-code-*/resources/native-binary/claude | tail -1)
"$C" plugin marketplace add https://github.com/yalcingurleksap/implico-ai-skills.git
"$C" plugin install sap-api-test@implico-sap
```

```powershell
# Windows (PowerShell)
$C = (Get-ChildItem "$env:USERPROFILE\.vscode\extensions\anthropic.claude-code-*\resources\native-binary\claude.exe" | Select-Object -Last 1).FullName
& $C plugin marketplace add https://github.com/yalcingurleksap/implico-ai-skills.git
& $C plugin install sap-api-test@implico-sap
```

Then open a new Claude conversation in VS Code (or reload the window). Check with `plugin list`.

The git URL can be HTTPS (uses your git credentials) or SSH (`git@github.com:yalcingurleksap/implico-ai-skills.git`, key without passphrase prompt).

Update: `claude plugin marketplace update implico-sap` and `claude plugin update sap-api-test@implico-sap` (or `"$C" ...` as above), then `/reload-plugins` in an open session or a new conversation in VS Code.

## Enable it for a whole project

Add this to the project's `.claude/settings.json` and commit it. Everyone who opens the project and trusts the folder gets the marketplace; each person installs the plugin once with `claude plugin install sap-api-test@implico-sap --scope project`.

```json
{
  "extraKnownMarketplaces": {
    "implico-sap": {
      "source": { "source": "git", "url": "https://github.com/yalcingurleksap/implico-ai-skills.git" }
    }
  },
  "enabledPlugins": {
    "sap-api-test@implico-sap": true
  }
}
```

## Develop and test a plugin locally

```bash
claude plugin validate ./plugins/sap-api-test
claude plugin validate .
claude --plugin-dir ./plugins/sap-api-test        # try it without installing
```

Raise `version` in `plugins/<name>/.claude-plugin/plugin.json` and in `.claude-plugin/marketplace.json` for every release.
