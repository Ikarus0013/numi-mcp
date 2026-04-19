"""
Numi simulation engine — standalone, self-contained.

Multi-agent buyer simulation based on the MiroFish architecture (arxiv.org/abs/2510.18155):
N synthetic buyer agents — each a contextual variant of a base ICP — independently
evaluate content and vote yes/maybe/no. The aggregate becomes a statistically
grounded Probability of Action (PoA) with a confidence interval.

When peec_context is provided, each agent is told what they've seen about the brand
in AI search results (ChatGPT/Perplexity/Gemini), making the simulation AI-search-aware.
"""

import asyncio
import json
import math
import os
import random
import re
from typing import Optional, Literal
from pydantic import BaseModel, Field
import anthropic


# ─────────────────────────────────────────────
# ICP Models
# ─────────────────────────────────────────────

class PsychographicDimension(BaseModel):
    primary_ambitions: list[str] = Field(default_factory=list)
    core_fears: list[str] = Field(default_factory=list)
    identity_statements: list[str] = Field(default_factory=list)
    values: list[str] = Field(default_factory=list)
    pain_points: list[str] = Field(default_factory=list)


class EnvironmentalDimension(BaseModel):
    load_level: str = "medium"
    decision_cycle: str = "solution-aware"
    team_size: Optional[str] = None
    industry: Optional[str] = None
    role: Optional[str] = None
    current_pressures: list[str] = Field(default_factory=list)


class HistoricalDimension(BaseModel):
    solution_awareness: str = "moderate"
    brand_exposure: list[str] = Field(default_factory=list)
    past_failures: list[str] = Field(default_factory=list)
    trust_anchors: list[str] = Field(default_factory=list)
    message_fatigue_level: str = "medium"


class SemanticDimension(BaseModel):
    tribal_vocabulary: list[str] = Field(default_factory=list)
    jargon_to_avoid: list[str] = Field(default_factory=list)
    preferred_communication_style: str = "direct"
    content_formats_trusted: list[str] = Field(default_factory=list)


class ICPProfile(BaseModel):
    id: Optional[str] = None
    name: str
    description: Optional[str] = None
    psychographic: PsychographicDimension
    environmental: EnvironmentalDimension
    historical: HistoricalDimension
    semantic: SemanticDimension


# ─────────────────────────────────────────────
# Simulation Models
# ─────────────────────────────────────────────

class AgentDecision(BaseModel):
    agent_id: int
    variant_tag: str
    decision: Literal["yes", "maybe", "no"]
    confidence: int
    reasoning: str


class SimulationDistribution(BaseModel):
    yes_count: int
    maybe_count: int
    no_count: int
    yes_pct: float
    maybe_pct: float
    no_pct: float


class SimulationRequest(BaseModel):
    content: str
    icp: ICPProfile
    channel: str = "cold_email"
    n_agents: int = 7
    context: Optional[str] = None
    peec_context: Optional[str] = None


class SimulationResponse(BaseModel):
    aggregate_poa: float
    poa_label: str
    confidence_interval_low: float
    confidence_interval_high: float
    distribution: SimulationDistribution
    agents: list[AgentDecision]
    simulation_summary: str
    n_agents: int
    channel: str
    icp_name: str
    peec_enriched: bool = False


# ─────────────────────────────────────────────
# Engine internals
# ─────────────────────────────────────────────

DECISION_WEIGHTS = {"yes": 100.0, "maybe": 50.0, "no": 0.0}

POA_LABEL_MAP = [
    (80, "Very High"),
    (60, "High"),
    (40, "Moderate"),
    (20, "Low"),
    (0, "Very Low"),
]

_PAIN_SALIENCE = [
    "Today this pain point is top of mind: {pain}. It came up in a team meeting this morning.",
    "You just dealt with {pain} in the last 24 hours — it's fresh and frustrating.",
    "You've been ignoring {pain} for weeks. Today it finally feels urgent.",
    "A colleague just flagged {pain} as the team's biggest bottleneck. You agree.",
    "You've tried to solve {pain} before and failed. You're skeptical but still looking.",
]

_LOAD_SNAPSHOTS = [
    "You're in back-to-back meetings today — you have 90 seconds of attention, max.",
    "It's a lighter day — you have some space to evaluate new solutions.",
    "You're under end-of-quarter pressure. Anything that doesn't solve an immediate problem gets ignored.",
    "You just got out of a frustrating all-hands. You're in a decision-making mood.",
    "You're at inbox zero for once. You're open to reading something useful.",
    "You have a board deck due Friday. Your time is extremely limited.",
    "You're in planning mode for next quarter. New solutions are on your radar.",
]

_DECISION_CYCLE_NUDGES = [
    "You're actively looking for a solution like this right now.",
    "You're not actively searching but would notice something directly relevant.",
    "You recently greenlit budget for a solution in this space.",
    "You're in evaluation mode — comparing 2-3 options this week.",
    "You don't have budget right now but you're building a business case.",
]


def _poa_label(score: float) -> str:
    for threshold, label in POA_LABEL_MAP:
        if score >= threshold:
            return label
    return "Very Low"


def _build_agent_prompt(
    agent_id: int,
    icp: ICPProfile,
    content: str,
    channel: str,
    context: Optional[str],
    peec_context: Optional[str],
    rng: random.Random,
) -> str:
    pain = rng.choice(icp.psychographic.pain_points) if icp.psychographic.pain_points else "unclear ROI on marketing spend"
    pain_snapshot = rng.choice(_PAIN_SALIENCE).format(pain=pain)
    load_snapshot = rng.choice(_LOAD_SNAPSHOTS)
    cycle_nudge = rng.choice(_DECISION_CYCLE_NUDGES)

    variant_tag = f"{icp.environmental.load_level}-load / {icp.environmental.decision_cycle} / {icp.historical.message_fatigue_level}-fatigue"

    peec_block = ""
    if peec_context:
        peec_block = f"""
## AI SEARCH CONTEXT (from Peec AI)
Before seeing this content, here is what you have seen about this brand in AI search results
(ChatGPT, Perplexity, Gemini). This shapes your prior perception of the sender:

{peec_context}
"""

    context_block = f"\n## CAMPAIGN CONTEXT\n{context}" if context else ""

    return f"""You are synthetic buyer agent #{agent_id}, a specific instance of the following ICP persona.

## YOUR PERSONA
Name: {icp.name}
Role: {icp.environmental.role or "Unknown"}
Industry: {icp.environmental.industry or "Unknown"}
Company stage: {icp.environmental.team_size or "Unknown"} team

Ambitions: {", ".join(icp.psychographic.primary_ambitions[:3])}
Core fears: {", ".join(icp.psychographic.core_fears[:3])}
Past failures: {", ".join(icp.historical.past_failures[:2]) if icp.historical.past_failures else "None noted"}
Message fatigue: {icp.historical.message_fatigue_level}
Trust anchors: {", ".join(icp.historical.trust_anchors[:2]) if icp.historical.trust_anchors else "Peer recommendations"}
Vocabulary they use: {", ".join(icp.semantic.tribal_vocabulary[:4]) if icp.semantic.tribal_vocabulary else "Standard business language"}

## YOUR CONTEXT TODAY (agent variant #{agent_id})
{pain_snapshot}
{load_snapshot}
{cycle_nudge}
{peec_block}{context_block}

## THE {channel.upper()} CONTENT TO EVALUATE
{content}

---

Based on who you are and your context today, would you take the desired action on this content?

Respond with ONLY a JSON object:
{{
  "decision": "yes" | "maybe" | "no",
  "confidence": <0-100>,
  "reasoning": "<exactly 2 sentences: what specifically triggered this decision and what would flip it>",
  "variant_tag": "{variant_tag}"
}}

Be honest and specific. A "maybe" means genuine consideration, not politeness. "No" is allowed."""


async def _run_agent(
    client: anthropic.AsyncAnthropic,
    agent_id: int,
    icp: ICPProfile,
    content: str,
    channel: str,
    context: Optional[str],
    peec_context: Optional[str],
    model: str,
    seed: int,
) -> AgentDecision:
    rng = random.Random(seed)
    prompt = _build_agent_prompt(agent_id, icp, content, channel, context, peec_context, rng)

    message = await client.messages.create(
        model=model,
        max_tokens=300,
        system=(
            "You are a synthetic buyer agent in a consumer simulation. "
            "Respond with ONLY valid JSON. No preamble, no markdown fences."
        ),
        messages=[{"role": "user", "content": prompt}],
    )

    raw = message.content[0].text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)

    data = json.loads(raw)
    return AgentDecision(
        agent_id=agent_id,
        variant_tag=data.get("variant_tag", f"variant-{agent_id}"),
        decision=data["decision"],
        confidence=int(data.get("confidence", 50)),
        reasoning=data["reasoning"],
    )


async def _run_synthesis(
    client: anthropic.AsyncAnthropic,
    icp: ICPProfile,
    content: str,
    channel: str,
    agents: list[AgentDecision],
    aggregate_poa: float,
    model: str,
) -> str:
    yes_agents = [a for a in agents if a.decision == "yes"]
    maybe_agents = [a for a in agents if a.decision == "maybe"]
    no_agents = [a for a in agents if a.decision == "no"]

    agent_summary = "\n".join(
        f"Agent {a.agent_id} ({a.variant_tag}): {a.decision.upper()} (confidence {a.confidence}) — {a.reasoning}"
        for a in agents
    )

    message = await client.messages.create(
        model=model,
        max_tokens=250,
        system="You are a GTM strategist synthesizing a multi-agent buyer simulation. Be specific and direct. No bullet points.",
        messages=[
            {
                "role": "user",
                "content": f"""A cohort of {len(agents)} synthetic buyers ({icp.name}) just evaluated this {channel} content.
Aggregate PoA: {aggregate_poa:.1f}% ({len(yes_agents)} yes / {len(maybe_agents)} maybe / {len(no_agents)} no)

Individual decisions:
{agent_summary}

Write a 3-sentence synthesis for the GTM team: what drove the yes/no split, what was the swing factor, and what one change would move the most maybes to yes.""",
            }
        ],
    )
    return message.content[0].text.strip()


def _compute_confidence_interval(decisions: list[AgentDecision], n: int) -> tuple[float, float]:
    scores = [DECISION_WEIGHTS[a.decision] for a in decisions]
    mean = sum(scores) / n
    variance = sum((s - mean) ** 2 for s in scores) / n
    std = math.sqrt(variance)
    margin = 1.28 * std / math.sqrt(n)
    return (max(0.0, round(mean - margin, 1)), min(100.0, round(mean + margin, 1)))


# ─────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────

SIMULATION_MODEL = "claude-haiku-4-5-20251001"
SYNTHESIS_MODEL = "claude-sonnet-4-6"


async def run_simulation(request: SimulationRequest) -> SimulationResponse:
    client = anthropic.AsyncAnthropic()
    channel = request.channel or "cold_email"
    base_seed = hash(request.content[:100]) % (2**31)

    tasks = [
        _run_agent(
            client=client,
            agent_id=i + 1,
            icp=request.icp,
            content=request.content,
            channel=channel,
            context=request.context,
            peec_context=request.peec_context,
            model=SIMULATION_MODEL,
            seed=base_seed + i,
        )
        for i in range(request.n_agents)
    ]

    agents = await asyncio.gather(*tasks)

    scores = [DECISION_WEIGHTS[a.decision] for a in agents]
    aggregate_poa = round(sum(scores) / len(scores), 1)
    ci_low, ci_high = _compute_confidence_interval(list(agents), request.n_agents)

    yes_count = sum(1 for a in agents if a.decision == "yes")
    maybe_count = sum(1 for a in agents if a.decision == "maybe")
    no_count = sum(1 for a in agents if a.decision == "no")
    n = request.n_agents

    distribution = SimulationDistribution(
        yes_count=yes_count,
        maybe_count=maybe_count,
        no_count=no_count,
        yes_pct=round(yes_count / n * 100, 1),
        maybe_pct=round(maybe_count / n * 100, 1),
        no_pct=round(no_count / n * 100, 1),
    )

    summary = await _run_synthesis(
        client=client,
        icp=request.icp,
        content=request.content,
        channel=channel,
        agents=list(agents),
        aggregate_poa=aggregate_poa,
        model=SYNTHESIS_MODEL,
    )

    return SimulationResponse(
        aggregate_poa=aggregate_poa,
        poa_label=_poa_label(aggregate_poa),
        confidence_interval_low=ci_low,
        confidence_interval_high=ci_high,
        distribution=distribution,
        agents=list(agents),
        simulation_summary=summary,
        n_agents=request.n_agents,
        channel=channel,
        icp_name=request.icp.name,
        peec_enriched=bool(request.peec_context),
    )


async def build_icp_from_seed(seed: str) -> ICPProfile:
    """Generate a structured ICPProfile from a plain-language seed description."""
    client = anthropic.AsyncAnthropic()

    message = await client.messages.create(
        model=SYNTHESIS_MODEL,
        max_tokens=1500,
        system=(
            "You are an expert B2B buyer persona researcher. "
            "Given a plain-language ICP description, generate a rich, realistic ICPProfile JSON. "
            "Respond with ONLY valid JSON matching the ICPProfile schema. No preamble."
        ),
        messages=[
            {
                "role": "user",
                "content": f"""Generate a complete ICPProfile JSON for this persona:

"{seed}"

The JSON must match this exact schema:
{{
  "name": "descriptive persona name",
  "description": "2-sentence narrative",
  "psychographic": {{
    "primary_ambitions": ["...", "...", "..."],
    "core_fears": ["...", "...", "..."],
    "identity_statements": ["...", "..."],
    "values": ["...", "..."],
    "pain_points": ["...", "...", "..."]
  }},
  "environmental": {{
    "load_level": "high|medium|low|overwhelmed",
    "decision_cycle": "unaware|problem-aware|solution-aware|vendor-evaluating|ready-to-buy",
    "team_size": "11-50",
    "industry": "B2B SaaS",
    "role": "VP of Sales",
    "current_pressures": ["...", "..."]
  }},
  "historical": {{
    "solution_awareness": "none|basic|moderate|expert",
    "brand_exposure": ["...", "..."],
    "past_failures": ["...", "..."],
    "trust_anchors": ["...", "..."],
    "message_fatigue_level": "low|medium|high|numb"
  }},
  "semantic": {{
    "tribal_vocabulary": ["...", "...", "...", "..."],
    "jargon_to_avoid": ["...", "..."],
    "preferred_communication_style": "direct|formal|casual|data-driven|peer-to-peer",
    "content_formats_trusted": ["...", "..."]
  }}
}}""",
            }
        ],
    )

    raw = message.content[0].text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\n?", "", raw)
        raw = re.sub(r"\n?```$", "", raw)

    data = json.loads(raw)
    return ICPProfile(**data)
