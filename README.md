# Numi MCP

**Simulate how B2B buyers respond to your GTM content — before you ship it.**

Numi MCP exposes a multi-agent buyer simulation engine as [MCP](https://modelcontextprotocol.io) tools. Give it a content angle and an ICP; get back a Probability of Action score and a ranked channel recommendation — in under 60 seconds.

Connect [Peec AI MCP](https://docs.peec.ai/mcp) alongside Numi to close the full loop: **Peec tells you what buyers are asking AI. Numi tells you which channel they respond to best.**

---

## Quick start

**Prerequisites:** Python 3.11+, Anthropic API key, [Claude Desktop](https://claude.ai/download)

```bash
# 1. Clone and install
git clone https://github.com/Ikarus0013/numi-mcp
cd numi-mcp
pip install -r requirements.txt

# 2. Add to Claude Desktop
mcp install server.py
```

Restart Claude Desktop. Then paste this into any Cowork conversation to test:

```
Use Numi to compare channels for this angle:
"Why cold outreach fails when AI already knows your brand"

ICP: VP of Marketing at a 30-80 person B2B SaaS, under pipeline pressure, high message fatigue.
```

You get a ranked list of channels with PoA scores, top buyer objections, and a one-line recommendation per channel. Done.

---

## Tools

Five tools — use them in sequence or individually.

| Tool | What it does | When to use |
|---|---|---|
| `build_icp` | Turns a plain-language persona into a structured ICP | Before any simulation |
| `compare_channels` | Ranks channels (blog, LinkedIn, Reddit, G2, YouTube, landing page) by buyer resonance + AI citation signal | Decide where to publish before you write |
| `simulate` | Scores content against a buyer cohort, returns PoA + distribution | Validate content before shipping |
| `simulate_with_peec` | Same as simulate — each buyer is pre-loaded with what they've seen about your brand in AI search | Validate content with brand perception context |
| `rank_content_plays` | Prioritises a list of content gaps by resonance + competitor citation volume | Plan a content calendar from Peec gap data |

---

## The full loop (with Peec AI MCP)

```
Peec AI MCP                            Numi MCP
─────────────────────────────────────  ──────────────────────────────────────
get_brand_report                    →  build_icp
  Which topics is AI citing              Who is my buyer?
  competitors for?

get_domain_report (gap filter)      →  compare_channels
  Which domains does AI cite             Which channel format does my ICP
  for this topic?                        respond to best?
                                         + weighted by AI citation signal

                                    →  simulate_with_peec
                                         Does this specific content land —
                                         given what buyers have already
                                         seen about me in AI search?

get_actions                         →  rank_content_plays
  What should I publish next?            Prioritised action plan with
                                         resonance scores per gap
```

**Peec tells you what to write about. Numi tells you where to publish it.**

---

## Weekly workflow prompt

Paste this into Claude every Monday. Change the one line marked `← swap this`:

```
I'm planning content for this week. Help me decide where to publish.

My ICP:
VP or Head of Marketing at a 20-100 person B2B SaaS. Responsible for pipeline.
Skeptical of generic content. Trusts data and peer recommendations. High message fatigue.

This week's content angle:  ← swap this
"How to know if your content is actually influencing pipeline — not just getting clicks"

Use Numi to:
1. Build a structured ICP from my description
2. Compare these channels: blog_post, linkedin_post, reddit_thread, g2_review
3. Tell me which to publish on first, which to save, and which to skip
```

If you also have Peec AI MCP connected, add:
```
Also factor in these AI citation rates from my Peec domain report this week:
{"reddit.com": 0.68, "g2.com": 0.44, "linkedin.com": 0.27, "medium.com": 0.19}
```

---

## Install the Claude Code skill (optional)

For a guided `/numi-channel-plan` slash command in Claude Code:

```bash
./install.sh
```

Restart Claude Code, then run `/numi-channel-plan` in any conversation for a step-by-step guided session.

---

## Manual config (alternative to `mcp install`)

Add to `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "Numi": {
      "command": "uv",
      "args": [
        "run",
        "--directory", "/path/to/numi-mcp",
        "--with", "mcp[cli]",
        "mcp", "run", "/path/to/numi-mcp/server.py"
      ],
      "env": {
        "ANTHROPIC_API_KEY": "sk-ant-..."
      }
    }
  }
}
```

**Add Peec AI MCP** for the full loop:

```bash
claude mcp add peec-ai --transport streamable-http https://api.peec.ai/mcp
```

---

## Architecture

Multi-agent buyer simulation based on the [MiroFish architecture](https://arxiv.org/abs/2510.18155). N synthetic buyer agents — each a contextual variant of the base ICP — independently evaluate content and vote yes/maybe/no. Each agent gets a randomised day snapshot: which pain point is top-of-mind today, cognitive load level, and where they are in their decision cycle. This captures realistic within-cohort variance.

Aggregate PoA = weighted vote average (yes=100, maybe=50, no=0) with an 80% confidence interval.

**Stack:** Python · [FastMCP](https://github.com/jlowin/fastmcp) · Claude Haiku (buyer agents) · Claude Sonnet (synthesis) · Pydantic

Built for the **Peec AI MCP Hackathon**.

---

## License

MIT
