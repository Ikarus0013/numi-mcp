"""
Numi MCP Server

Exposes Numi's multi-agent buyer simulation engine as MCP tools that any
Claude agent (or MCP-compatible client) can call to validate GTM content
before it ships.

Five tools:
  - build_icp           : generate a structured ICP from plain language
  - simulate            : run content against a buyer cohort, get a PoA score
  - simulate_with_peec  : same, enriched with PEEC AI brand visibility context
  - rank_content_plays  : prioritize a list of content gaps by resonance + citability
  - compare_channels    : rank channels by buyer resonance + AI citation signal for a content angle

Typical workflow with PEEC AI MCP:
  1. Claude calls PEEC AI MCP to get content gaps (get_brand_report, get_actions)
  2. Claude calls numi:build_icp to define the target buyer
  3. Claude calls numi:simulate_with_peec for each gap
  4. Claude calls numi:rank_content_plays to get a prioritized action plan
  5. Claude calls numi:compare_channels to decide which format to publish first

Usage:
  mcp install server.py
  mcp run server.py
"""

import asyncio
import json
import os
import re
from typing import Optional
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
import anthropic

from simulate import build_icp_from_seed, run_simulation, SimulationRequest, SYNTHESIS_MODEL

load_dotenv()

mcp = FastMCP(
    "Numi",
    instructions=(
        "Numi simulates how real B2B buyers respond to your GTM content. "
        "Use build_icp to define your target persona. "
        "Use compare_channels to decide which format to publish on first — it runs parallel buyer simulations "
        "across blog, LinkedIn, Reddit, G2, YouTube, and landing page, optionally weighted by Peec AI citation signal. "
        "Use simulate or simulate_with_peec to score the actual content once you've chosen a channel. "
        "Use simulate_with_peec to enrich the simulation with PEEC AI brand visibility data — "
        "what buyers have already seen about your brand in ChatGPT/Perplexity/Gemini. "
        "Use rank_content_plays after scoring multiple gaps to get a prioritized publishing action plan."
    ),
)


@mcp.tool()
async def build_icp(seed: str) -> dict:
    """
    Generate a structured ICP (Ideal Customer Profile) from a plain-language description.

    Use this before calling simulate to define who you're targeting.

    Args:
        seed: Plain-language persona description.
              Example: "VP of Sales at a 50-person Series A B2B SaaS company,
                        under quota pressure, high message fatigue"

    Returns:
        Full ICPProfile with psychographic, environmental, historical, and semantic dimensions.
        Pass the entire returned object as the `icp` parameter to simulate or simulate_with_peec.
    """
    icp = await build_icp_from_seed(seed)
    return icp.model_dump()


@mcp.tool()
async def simulate(
    content: str,
    icp: dict,
    channel: str = "cold_email",
    n_agents: int = 7,
    context: Optional[str] = None,
) -> dict:
    """
    Simulate how a cohort of synthetic buyers responds to your GTM content.

    Runs N independent buyer agents — each a contextual variant of your ICP —
    and aggregates their yes/maybe/no votes into a Probability of Action (PoA) score.

    Args:
        content:   The GTM content to evaluate (email copy, LinkedIn message, ad, landing page, etc.)
        icp:       ICPProfile dict from build_icp, or your own structured ICP.
        channel:   Content channel — cold_email | linkedin | ad_copy | landing_page | blog_post
        n_agents:  Number of synthetic buyer agents (3–15 recommended; 7 is the default for speed)
        context:   Optional campaign context (offer details, competitive positioning, etc.)

    Returns:
        - aggregate_poa: Probability of Action score (0–100)
        - poa_label: Very Low / Low / Moderate / High / Very High
        - confidence_interval_low / high: 80% CI bounds
        - distribution: yes/maybe/no counts and percentages
        - simulation_summary: 3-sentence GTM synthesis with swing factors and improvement recommendations
        - agents: individual decisions with reasoning
    """
    from simulate import ICPProfile

    request = SimulationRequest(
        content=content,
        icp=ICPProfile(**icp),
        channel=channel,
        n_agents=min(max(n_agents, 3), 15),
        context=context,
    )
    result = await run_simulation(request)
    return result.model_dump()


@mcp.tool()
async def simulate_with_peec(
    content: str,
    icp: dict,
    peec_context: str,
    channel: str = "cold_email",
    n_agents: int = 7,
    context: Optional[str] = None,
) -> dict:
    """
    Simulate buyer response to GTM content, enriched with PEEC AI brand visibility data.

    This is the AI-search-aware simulation: each synthetic buyer agent is told what
    they have seen about your brand in ChatGPT, Perplexity, and Gemini before they
    read your content. Their prior from AI search shapes how they evaluate your message.

    How to get peec_context:
        1. Use the PEEC AI MCP (https://api.peec.ai/mcp) to query brand visibility.
           Ask something like: "What does AI search say about [brand]?"
        2. Pass the returned visibility summary as the `peec_context` parameter here.

    Args:
        content:      The GTM content to evaluate.
        icp:          ICPProfile dict from build_icp.
        peec_context: Brand visibility text from PEEC AI MCP — what buyers have seen
                      about this brand in AI search results. Get this by calling the
                      PEEC AI MCP server first, then pass the result here.
        channel:      cold_email | linkedin | ad_copy | landing_page | blog_post
        n_agents:     Number of synthetic buyer agents (3–15; default 7)
        context:      Optional campaign context.

    Returns:
        Same as simulate, plus:
        - peec_enriched: true (confirms PEEC context was injected)
        The simulation_summary will reflect how AI search perception influenced buyer decisions.
    """
    from simulate import ICPProfile

    request = SimulationRequest(
        content=content,
        icp=ICPProfile(**icp),
        channel=channel,
        n_agents=min(max(n_agents, 3), 15),
        context=context,
        peec_context=peec_context,
    )
    result = await run_simulation(request)
    return result.model_dump()


@mcp.tool()
async def rank_content_plays(
    gaps: list,
    icp_name: str = "B2B buyer",
    brand_domain: str = "",
) -> dict:
    """
    Prioritize a list of content gaps into a ranked publishing action plan.

    Call this after running simulate_with_peec on multiple gaps from PEEC AI MCP.
    It combines resonance scores, competitor citation volume, and vote distributions
    into a final ranked plan with an actionable narrative for each play.

    Args:
        gaps: List of gap objects. Each gap should include:
              - gap_title (str): the content opportunity title
              - competitor_domain (str): the domain currently winning this gap
              - competitor_citations (int): AI citations the competitor has for this gap
              - resonance_score (float): Numi PoA score 0-100 from simulate_with_peec
              - distribution (dict, optional): {yes_count, maybe_count, no_count}
              - top_objections (list[str], optional): top friction points from simulation
              - simulation_summary (str, optional): Numi synthesis text

        icp_name (str): name of the target ICP persona (for the narrative)
        brand_domain (str): your brand domain (for the narrative)

    Returns:
        - ranked_plays: list of gaps sorted by priority score, each with:
            - rank: 1-based position
            - gap_title: content opportunity
            - competitor_domain: who you are displacing
            - resonance_score: buyer resonance (0-100)
            - competitor_citations: size of the AI citation gap
            - priority_score: composite score (0-100)
            - publish_rationale: one-sentence why this ranks here
            - top_objection: the main buyer friction to address in the content
        - action_plan_summary: 3-sentence narrative covering what to publish first, why, and what to watch
        - total_gaps_evaluated: int
    """
    if not gaps:
        return {"error": "No gaps provided. Pass at least one gap with resonance_score."}

    scored = []
    for g in gaps:
        title = g.get("gap_title", "Untitled gap")
        competitor = g.get("competitor_domain", "unknown")
        citations = float(g.get("competitor_citations", 10))
        resonance = float(g.get("resonance_score", 50))
        distribution = g.get("distribution", {})
        objections = g.get("top_objections", [])
        summary = g.get("simulation_summary", "")

        # Normalize citations to 0-100 scale (cap at 100 citations as "full market")
        citation_score = min(citations / 100.0 * 100, 100)

        # Priority = 60% resonance + 40% citation opportunity (bigger gap = bigger prize)
        priority = round(0.6 * resonance + 0.4 * citation_score, 1)

        scored.append({
            "gap_title": title,
            "competitor_domain": competitor,
            "competitor_citations": int(citations),
            "resonance_score": resonance,
            "priority_score": priority,
            "distribution": distribution,
            "top_objections": objections,
            "simulation_summary": summary,
        })

    scored.sort(key=lambda x: x["priority_score"], reverse=True)

    # Build LLM synthesis for rationale per gap + overall plan
    gap_lines = "\n".join(
        f"Rank {i+1}: {g['gap_title']} | competitor: {g['competitor_domain']} "
        f"({g['competitor_citations']} citations) | resonance: {g['resonance_score']} | "
        f"priority: {g['priority_score']} | "
        f"distribution: {g.get('distribution', {})} | "
        f"objections: {', '.join(g['top_objections'][:2]) if g['top_objections'] else 'none noted'}"
        for i, g in enumerate(scored)
    )

    client = anthropic.AsyncAnthropic()
    synthesis_prompt = f"""You are a GTM content strategist. A brand ({brand_domain or "B2B brand"}) has run Numi buyer simulations on {len(scored)} content gaps from PEEC AI. Here are the ranked results:

{gap_lines}

Target ICP: {icp_name}

Write:
1. A one-sentence publish_rationale for each ranked gap (why it is ranked where it is, what makes it worth doing now or later)
2. A 3-sentence action_plan_summary: what to publish first and why, the key swing factor across the list, and one strategic watch-out

Respond with ONLY valid JSON:
{{
  "rationales": [
    {{"rank": 1, "rationale": "..."}},
    ...
  ],
  "action_plan_summary": "..."
}}"""

    message = await client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=600,
        system="You are a GTM content strategist. Respond with ONLY valid JSON. No preamble.",
        messages=[{"role": "user", "content": synthesis_prompt}],
    )

    raw = message.content[0].text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)

    synthesis = json.loads(raw)
    rationale_map = {r["rank"]: r["rationale"] for r in synthesis.get("rationales", [])}

    ranked_plays = []
    for i, g in enumerate(scored):
        rank = i + 1
        top_obj = g["top_objections"][0] if g["top_objections"] else (
            g.get("simulation_summary", "")[:120] or "No objections recorded"
        )
        ranked_plays.append({
            "rank": rank,
            "gap_title": g["gap_title"],
            "competitor_domain": g["competitor_domain"],
            "competitor_citations": g["competitor_citations"],
            "resonance_score": g["resonance_score"],
            "priority_score": g["priority_score"],
            "publish_rationale": rationale_map.get(rank, ""),
            "top_objection": top_obj,
        })

    return {
        "ranked_plays": ranked_plays,
        "action_plan_summary": synthesis.get("action_plan_summary", ""),
        "total_gaps_evaluated": len(scored),
    }


# Channel → likely domain(s) cited in AI search results
_CHANNEL_DOMAIN_HINTS: dict[str, list[str]] = {
    "blog_post": ["medium.com", "substack.com", "hubspot.com", "blog."],
    "linkedin_post": ["linkedin.com"],
    "reddit_thread": ["reddit.com"],
    "landing_page": [],  # brand-specific; no universal domain mapping
    "g2_review": ["g2.com", "capterra.com", "trustradius.com"],
    "youtube_video": ["youtube.com"],
}

_CITATION_THRESHOLDS = [(0.4, "high"), (0.15, "medium"), (0.03, "low"), (0.0, "none")]
_CITATION_SCORES = {"high": 100, "medium": 67, "low": 33, "none": 0}

_DEFAULT_CHANNELS = ["blog_post", "linkedin_post", "reddit_thread", "landing_page", "g2_review", "youtube_video"]


def _citation_signal(channel: str, peec_data: dict) -> str:
    """Return high/medium/low/none based on Peec domain citation rates for a channel."""
    hints = _CHANNEL_DOMAIN_HINTS.get(channel, [])
    if not hints:
        return "none"
    best = 0.0
    for domain, value in peec_data.items():
        rate = float(value) if isinstance(value, (int, float)) else float(
            value.get("citation_rate", value.get("retrieval_rate", 0))
        )
        domain_lower = domain.lower()
        if any(hint in domain_lower for hint in hints):
            best = max(best, rate)
    for threshold, label in _CITATION_THRESHOLDS:
        if best >= threshold:
            return label
    return "none"


@mcp.tool()
async def compare_channels(
    content_angle: str,
    icp: dict,
    channels: Optional[list] = None,
    peec_citation_data: Optional[dict] = None,
    n_agents: int = 5,
) -> dict:
    """
    Rank content channels by buyer resonance + AI citation signal for a given content angle.

    Runs buyer simulations in parallel — one per channel — then combines Probability of
    Action (PoA) scores with optional Peec AI citation data to produce a ranked channel plan.

    This closes the Peec → Numi loop: Peec tells you which domains AI cites most;
    Numi tells you which formats your ICP actually responds to. Combined, you get the
    channel where both humans and AI will engage with your content.

    Args:
        content_angle:     What the content is about (plain English).
                           Example: "how B2B buyers evaluate GTM tools before talking to sales"
        icp:               ICPProfile dict from build_icp, or your own structured ICP.
        channels:          List of channels to compare. Defaults to:
                           ["blog_post", "linkedin_post", "reddit_thread",
                            "landing_page", "g2_review", "youtube_video"]
        peec_citation_data: Optional dict of domain → citation rate from Peec MCP's
                            get_domain_report. Used to weight ranking by AI citation signal
                            (60% PoA + 40% citation). Without it, ranking is PoA-only.
                            Example: {"reddit.com": 0.72, "linkedin.com": 0.28}
        n_agents:          Buyers per simulation (3–10). Default 5 — lower than simulate
                           to keep runtime reasonable across N channels.

    Returns:
        - ranked_channels: list sorted by combined rank, each with:
            - channel: channel identifier
            - poa_score: buyer resonance 0-100
            - poa_label: Very Low / Low / Moderate / High / Very High
            - citation_signal: high / medium / low / none (only when peec_citation_data provided)
            - combined_rank: 1-based rank
            - top_objection: main buyer friction from simulation
            - recommendation: one-sentence publish guidance
        - summary: 2-sentence strategic overview
        - peec_enriched: true if citation data was used in ranking
    """
    from simulate import ICPProfile

    channels = channels or _DEFAULT_CHANNELS
    icp_profile = ICPProfile(**icp)

    async def _run_channel(channel: str):
        request = SimulationRequest(
            content=content_angle,
            icp=icp_profile,
            channel=channel,
            n_agents=min(max(n_agents, 3), 10),
        )
        return channel, await run_simulation(request)

    results = await asyncio.gather(*[_run_channel(ch) for ch in channels])

    # Score and collect per-channel data
    scored = []
    for channel, result in results:
        friction = [a for a in result.agents if a.decision in ("no", "maybe")]
        top_objection = friction[0].reasoning[:200] if friction else ""

        signal = _citation_signal(channel, peec_citation_data) if peec_citation_data else None
        combined = (
            0.6 * result.aggregate_poa + 0.4 * _CITATION_SCORES[signal]
            if signal is not None
            else result.aggregate_poa
        )

        scored.append({
            "channel": channel,
            "poa_score": round(result.aggregate_poa),
            "poa_label": result.poa_label,
            "citation_signal": signal,
            "combined_score": round(combined, 1),
            "top_objection": top_objection,
        })

    scored.sort(key=lambda x: x["combined_score"], reverse=True)

    # LLM synthesis: per-channel recommendations + overall summary
    lines = "\n".join(
        f"Rank {i+1}: {s['channel']} | PoA {s['poa_score']} ({s['poa_label']})"
        + (f" | citation signal: {s['citation_signal']}" if s["citation_signal"] else "")
        + f" | top friction: {s['top_objection'][:120] or 'none'}"
        for i, s in enumerate(scored)
    )
    peec_note = (
        "Peec AI citation data included — final rank = 60% buyer PoA + 40% AI citation signal."
        if peec_citation_data
        else "No Peec citation data — ranked by buyer resonance (PoA) only."
    )

    client = anthropic.AsyncAnthropic()
    msg = await client.messages.create(
        model=SYNTHESIS_MODEL,
        max_tokens=800,
        system="You are a GTM content strategist. Respond with ONLY valid JSON. No preamble.",
        messages=[{
            "role": "user",
            "content": f"""A brand tested the content angle "{content_angle}" across {len(channels)} channels.

ICP: {icp_profile.name}
{peec_note}

Results (best to worst):
{lines}

Write:
1. A one-sentence recommendation for each channel (why publish here first, or why deprioritize)
2. A 2-sentence summary: the best play and the key strategic insight across the full ranking

Respond with ONLY valid JSON:
{{
  "recommendations": [
    {{"channel": "reddit_thread", "recommendation": "..."}},
    ...
  ],
  "summary": "..."
}}""",
        }],
    )

    raw = msg.content[0].text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)

    synthesis = json.loads(raw)
    rec_map = {r["channel"]: r["recommendation"] for r in synthesis.get("recommendations", [])}

    ranked_channels = []
    for rank, s in enumerate(scored, 1):
        entry: dict = {
            "channel": s["channel"],
            "poa_score": s["poa_score"],
            "poa_label": s["poa_label"],
            "combined_rank": rank,
            "top_objection": s["top_objection"],
            "recommendation": rec_map.get(s["channel"], ""),
        }
        if s["citation_signal"] is not None:
            entry["citation_signal"] = s["citation_signal"]
        ranked_channels.append(entry)

    return {
        "ranked_channels": ranked_channels,
        "summary": synthesis.get("summary", ""),
        "peec_enriched": bool(peec_citation_data),
    }


if __name__ == "__main__":
    mcp.run()
