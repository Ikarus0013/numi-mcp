"""
Numi MCP Server

Exposes Numi's multi-agent buyer simulation engine as MCP tools that any
Claude agent (or MCP-compatible client) can call to validate GTM content
before it ships.

Three tools:
  - build_icp        : generate a structured ICP from plain language
  - simulate         : run content against a buyer cohort, get a PoA score
  - simulate_with_peec: same, enriched with PEEC AI brand visibility context

Usage:
  mcp install server.py
  mcp run server.py
"""

import asyncio
import os
from typing import Optional
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

from simulate import build_icp_from_seed, run_simulation, SimulationRequest

load_dotenv()

mcp = FastMCP(
    "Numi",
    instructions=(
        "Numi simulates how real B2B buyers respond to your GTM content. "
        "Use build_icp to define your target persona, then simulate to score content. "
        "Use simulate_with_peec to enrich the simulation with PEEC AI brand visibility data — "
        "what buyers have already seen about your brand in ChatGPT/Perplexity/Gemini."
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


if __name__ == "__main__":
    mcp.run()
