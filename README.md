# Numi MCP

**Simulate how real B2B buyers respond to your GTM content — before you ship it.**

Numi MCP is a [Model Context Protocol](https://modelcontextprotocol.io) server that exposes Numi's multi-agent buyer simulation engine as tools any Claude agent can call. Before sending an outreach email, publishing a landing page, or launching an ad — your agent validates it against a cohort of synthetic buyers and gets a Probability of Action (PoA) score.

Connect [PEEC AI MCP](https://docs.peec.ai/mcp/introduction) alongside Numi MCP to enrich simulations with what buyers have already seen about your brand in ChatGPT, Perplexity, and Gemini.

---

## How it works

1. Claude calls `numi:build_icp` to define the target persona.
2. (Optional) Claude calls `numi:compare_channels` to decide which format to publish on first — simulates buyer resonance across blog, LinkedIn, Reddit, G2, YouTube, and landing page in parallel, optionally weighted by Peec AI citation signal.
3. Claude writes (or receives) GTM content for the winning channel.
4. Claude calls `numi:simulate` — 7 synthetic buyer agents (contextual variants of your ICP) independently vote yes/maybe/no. Their aggregate becomes a **Probability of Action** score with a confidence interval.
5. (Optional) Claude calls PEEC AI MCP to get brand visibility data, then calls `numi:simulate_with_peec` — same simulation, but each agent is told what they've seen about your brand in AI search before they read your content.
6. If PoA < 70%, Claude revises. If PoA ≥ 70%, it ships.

The PEEC integration captures a real effect: buyers don't evaluate your outreach in a vacuum. Their prior from AI search shapes how they read your message. And `compare_channels` closes the loop: Peec tells you which formats AI cites — Numi tells you which formats your buyers respond to.

---

## Demo

```
User: Write a cold email for Numi targeting VP Sales at Series A SaaS companies.

Claude: [writes email]

Claude → numi:simulate
  PoA: 43% (Moderate)
  "Too generic, doesn't address pipeline visibility pain. The swing factor is
   specificity — maybes want a concrete before/after tied to their quota gap."

Claude: [revises email with specific pain point + outcome]

Claude → peec_ai:get_brand_visibility (brand: "Numi")
  → "Numi appears in AI search as a GTM simulation tool for B2B SaaS teams..."

Claude → numi:simulate_with_peec (peec_context: above)
  PoA: 78% (High)
  "Brand recognition from AI search gave buyers a positive prior — the revised
   specificity landed. Ship it."

Claude: High confidence. Sending.
```

---

## Tools

### `build_icp`
Generate a structured ICP from plain language.

```
Input:  seed — "VP of Sales at a 50-person Series A SaaS, under quota pressure"
Output: Full ICPProfile with psychographic, environmental, historical, semantic dimensions
```

### `simulate`
Run GTM content against a cohort of synthetic buyers.

```
Input:  content, icp (from build_icp), channel, n_agents (default 7)
Output: aggregate_poa, poa_label, confidence_interval, distribution (yes/maybe/no),
        simulation_summary, individual agent decisions with reasoning
```

### `simulate_with_peec`
Same as `simulate`, enriched with PEEC AI brand visibility context.

```
Input:  content, icp, peec_context (from PEEC AI MCP), channel, n_agents
Output: Same as simulate with peec_enriched: true
        Each agent's decision reflects what they've seen about your brand in AI search
```

### `compare_channels`
Rank content channels by buyer resonance + AI citation signal for a given content angle.

Runs simulations in parallel — one per channel — and combines PoA scores with optional Peec domain citation data. Use this to decide which format to publish first before you write the full piece.

```
Input:  content_angle — plain-language description of the content topic
        icp           — ICPProfile from build_icp
        channels      — (optional) list of channels to test; defaults to:
                        ["blog_post", "linkedin_post", "reddit_thread",
                         "landing_page", "g2_review", "youtube_video"]
        peec_citation_data — (optional) dict of domain → citation rate from Peec MCP's
                             get_domain_report; e.g. {"reddit.com": 0.72, "linkedin.com": 0.28}
        n_agents      — buyers per channel (default 5)

Output: ranked_channels — sorted list with:
          channel, poa_score, poa_label, citation_signal (if Peec data provided),
          combined_rank, top_objection, recommendation
        summary       — 2-sentence strategic overview
        peec_enriched — true if citation data influenced ranking
```

Ranking logic:
- **With Peec data:** `combined_score = 60% PoA + 40% citation signal`
- **Without Peec data:** ranked purely by PoA

**Example prompt (copy-paste into Claude with both MCPs connected):**

```
First, get my domain report from Peec AI for numigtm.com — I want the citation rates per domain.

Then use Numi to compare channels for this content angle:
  "Why cold email response rates drop when buyers have already googled you"

ICP: VP of Marketing at a 20-100 person B2B SaaS company, under pipeline pressure,
     skeptical of outreach that feels generic.

Pass the Peec domain citation data to compare_channels so the ranking factors in
which formats AI engines are actually citing for this topic.
```

---

## Install

**Prerequisites:** Python 3.11+, an Anthropic API key, [Claude Desktop](https://claude.ai/download)

```bash
git clone https://github.com/Ikarus0013/numi-mcp
cd numi-mcp
pip install -r requirements.txt
cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY
```

**Add to Claude Desktop:**

```bash
mcp install server.py
```

Or add manually to `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "numi": {
      "command": "python",
      "args": ["/path/to/numi-mcp/server.py"],
      "env": {
        "ANTHROPIC_API_KEY": "sk-ant-..."
      }
    }
  }
}
```

**Add PEEC AI MCP** (for `simulate_with_peec`):

Follow setup at [docs.peec.ai/mcp/introduction](https://docs.peec.ai/mcp/introduction). Once both servers are connected in Claude Desktop, Claude can call PEEC MCP for brand context and pass it directly to `numi:simulate_with_peec`.

---

## Architecture

The simulation engine is based on the [MiroFish architecture](https://arxiv.org/abs/2510.18155): N synthetic buyer agents — each a contextual variant of the base ICP — independently evaluate content and vote yes/maybe/no. Each agent gets a randomized "day snapshot": which pain point is top-of-mind, cognitive load level, and where they are in their decision cycle. This captures realistic within-cohort variance.

Aggregate PoA = weighted vote average (yes=100, maybe=50, no=0), with an 80% confidence interval.

**Stack:** Python + [FastMCP](https://github.com/jlowin/fastmcp) · Claude Haiku for buyer agents · Claude Sonnet for synthesis · Pydantic models throughout

---

## Hackathon context

Built for the PEEC AI MCP Hackathon. The core thesis: AI-search-aware GTM simulation.

Buyers form a prior about your brand from ChatGPT/Perplexity/Gemini before they read your outreach. `simulate_with_peec` is the only simulation tool that accounts for that. PEEC AI surfaces what buyers have seen about you — Numi uses it to adjust how each synthetic agent evaluates your content.

---

## License

MIT
