---
name: numi-channel-plan
description: Weekly channel planning workflow — uses Numi MCP (and optionally Peec AI MCP) to rank content channels by buyer resonance and AI citation signal before writing anything. Calls build_icp then compare_channels, returns a ranked channel list with PoA scores, top objections, and a clear publish-first recommendation. Use when deciding where to publish a content angle, choosing between blog vs LinkedIn vs Reddit vs G2, or planning a weekly content calendar.
user-invocable: true
---

# Numi Channel Plan

## Role

For a given content angle and ICP, produce a ranked channel recommendation before any content is written. Takes 60 seconds. No content needed upfront — just the topic and who you're targeting.

## When to use

- "Where should I publish this week?"
- "Should I write a blog post or a Reddit thread about X?"
- "Which channel will my ICP respond to best?"
- "I have Peec gap data — which format do I publish in?"
- "Help me decide where to put my content before I write it"

## What you need

Ask the user for:
1. **Content angle** — what the content is about (one sentence, plain English)
2. **ICP description** — who they're targeting (plain language; no need for structured ICP yet)
3. **(Optional) Peec citation data** — if they have Peec AI MCP connected, ask if they want to pull domain citation rates to weight the ranking

If they don't have Peec connected, proceed without it — Numi ranks by buyer resonance (PoA) only.

---

## Steps

### Step 1 — Build the ICP

Call `numi:build_icp` with the user's persona description.

If the user already has a structured ICP dict from a previous `build_icp` call, skip this and use it directly.

### Step 2 — Pull Peec citation data (if available)

If Peec AI MCP is connected, call `get_domain_report` for the user's project with the gap filter to find which domains AI cites for the relevant topic.

Extract a flat dict of `domain → citation_rate` from the results. Example:
```json
{"reddit.com": 0.71, "g2.com": 0.48, "linkedin.com": 0.29, "medium.com": 0.19}
```

If Peec is not connected or the user skips this, pass no `peec_citation_data` — the ranking will be PoA-only and `peec_enriched` will be false.

### Step 3 — Compare channels

Call `numi:compare_channels` with:
- `content_angle` — the user's topic sentence
- `icp` — the full dict from Step 1
- `channels` — use the default list unless the user specified otherwise: `["blog_post", "linkedin_post", "reddit_thread", "landing_page", "g2_review", "youtube_video"]`
- `peec_citation_data` — from Step 2 if available
- `n_agents` — 5 (default; increase to 7 if the user wants higher confidence)

### Step 4 — Present results

Do **not** dump raw JSON. Format as follows:

**Ranked channels table:**

| Rank | Channel | PoA | Citation Signal | Recommendation |
|---|---|---|---|---|
| 1 | reddit_thread | 74% (High) | high | Publish here first — ... |
| 2 | blog_post | 61% (Moderate) | medium | Strong backup — ... |
| ... | ... | ... | ... | ... |

Omit the Citation Signal column if `peec_enriched` is false.

**Top objection per channel** — one line each, from the `top_objection` field.

**Summary** — the `summary` field verbatim, then a single bold bottom line:

> **Bottom line: Publish [channel] first. [One sentence on why based on the data.]**

---

## Ranking logic (explain if user asks)

- **With Peec data:** `combined_score = 60% buyer PoA + 40% AI citation signal`
  - Citation signal: high = 100, medium = 67, low = 33, none = 0
  - Channel → domain mapping: LinkedIn → linkedin.com, Reddit → reddit.com, G2 → g2.com / capterra.com, YouTube → youtube.com, blog → medium.com / substack.com
- **Without Peec data:** ranked purely by PoA

---

## Error handling

- If `build_icp` fails or returns an unexpected shape, ask the user to simplify their ICP description and retry
- If `compare_channels` times out on many channels, suggest reducing to 3–4 channels and re-running
- If Peec domain report returns no data, proceed without citation weighting and note it in the output
