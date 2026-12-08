# Implico SAP - Claude Code plugins

Claude Code plugin marketplace of the Implico SAP Product Delivery team.

| Plugin | What it does |
|---|---|
| [`sap-api-test`](plugins/sap-api-test/README.md) | OData API tests for OID / OKE from JSON test files (Postman replacement) |

## Install

In Claude Code (once per user):

```
/plugin marketplace add https://github.com/yalcingurleksap/implico-ai-skills.git
/plugin install sap-api-test@implico-sap
```

Or from the terminal:

```bash
claude plugin marketplace add https://github.com/yalcingurleksap/implico-ai-skills.git
claude plugin install sap-api-test@implico-sap
```

The git URL can be HTTPS (uses your git credentials) or SSH (`git@github.com:yalcingurleksap/implico-ai-skills.git`, key without passphrase prompt).

Update: `claude plugin update sap-api-test@implico-sap`, then `/reload-plugins` in an open session.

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
