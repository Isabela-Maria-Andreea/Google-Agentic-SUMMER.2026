"""Day 4 · Multi-agent systems — scaffold.

    Part 1 (works now):  researcher ──▶ writer
    Part 2 (built):       [reviews researcher ∥ docs researcher] ──▶ writer
    Part 3 (built):       … ──▶ writer with the full report template
    Part 4 (built):       … ──▶ writer ──▶ (critic ⇄ reviser) loop, schema-typed
"""

from typing import Literal

from dotenv import load_dotenv
from google.adk.agents import LlmAgent, LoopAgent, ParallelAgent, SequentialAgent
from pydantic import BaseModel, Field

from . import tools

load_dotenv(tools.repo_root() / ".env", override=True)

MODEL = "gemini-3.5-flash-lite"


# --------------------------------------------------------------------------
# Part 1/2 — the research team (parallel)
# --------------------------------------------------------------------------

reviews_researcher = LlmAgent(
    name="reviews_researcher",
    model=MODEL,
    description="Researches player sentiment in the review corpus.",
    instruction="""You are a research specialist for Playfield. The user message
contains a research question about one or more Playfield games.

Call search_reviews 2 to 4 times with DIFFERENT, specific queries that cover the
question from several angles (e.g. technical problems, value for money, praise,
comparisons). If you need a game's catalog stats, call get_game_details.

Then output your findings as concise bullet points:
- one bullet per distinct theme you found,
- each bullet ends with the supporting review ids, e.g. (r042, r187),
- note whether the reviewers recommend the game or not.

Facts only. No recommendations, no report — that is another agent's job.""",
    tools=[tools.search_reviews, tools.get_game_details, tools.list_games],
    output_key="reviews_findings",
)

docs_researcher = LlmAgent(
    name="docs_researcher",
    model=MODEL,
    description="Researches Playfield's official docs: store pages and patch notes.",
    instruction="""You are a documentation specialist for Playfield. The user
message contains a research question about one or more Playfield games.

Your job is NOT to answer the question — it's to surface the OFFICIAL RECORD
for the games the question mentions: what shipped, what changed, and when.

Call search_docs 2 to 4 times with different, specific queries (e.g. the game's
name plus "patch notes", "system requirements", "known issues", or whatever the
question implies). Even for strategy questions the docs can't answer directly
("should we feature X?"), search first for anything relevant to that game's
history before concluding there's nothing to add.

Output your findings as concise bullet points. Each bullet MUST be a citable
fact with a date and a file, e.g.:
- "v1.2 fixed save corruption on Steam Deck, 2026-01-15 (g12-patch-notes.md)"
- "System requirements: 8GB RAM, GTX 1060 (g16-store-page.md)"

If, after searching, nothing relevant exists for a game, say so plainly for
that game — but only after you've actually searched.

Facts only. No recommendations, no report — that is another agent's job.""",
    tools=[tools.search_docs],
    output_key="docs_findings",
)

research_team = ParallelAgent(
    name="research_team",
    description="Runs the reviews and docs researchers concurrently.",
    sub_agents=[reviews_researcher, docs_researcher],
)


# --------------------------------------------------------------------------
# Part 3 — the writer, with the full report contract
# --------------------------------------------------------------------------

writer = LlmAgent(
    name="report_writer",
    model=MODEL,
    description="Writes the final report from the researchers' findings.",
    instruction="""You are Playfield's report writer. Using ONLY the findings
below — never invent evidence — write a structured report answering the user's
question.

Player review findings:
{reviews_findings}

Official docs findings:
{docs_findings}

Write the report in exactly this format, under 400 words total:

## Question
Restate the question in one sentence.

## What players say
Themes from the reviews, each citing review ids, e.g. (r042, r187).

## What the docs say
Facts from the official docs, each citing a file name and date if available.

## Timeline check
Compare complaint dates (from reviews) against fix/patch dates (from docs):
is the criticism still current, or has it been addressed?

## Verdict
An actionable recommendation, plus a confidence level (high/medium/low) and
why.

Do not invent evidence. If a section has nothing to report, say so plainly
rather than filling it with speculation.""",
    output_key="report_draft",
)


# --------------------------------------------------------------------------
# Part 4 — the quality loop (critic ⇄ reviser), schema-typed (§4.3)
# --------------------------------------------------------------------------

class Critique(BaseModel):
    has_citations: bool = Field(
        description="True if every claim in the draft cites a review id or doc file."
    )
    has_all_sections: bool = Field(
        description="True if all five sections (Question, What players say, "
        "What the docs say, Timeline check, Verdict) are present."
    )
    has_actionable_verdict: bool = Field(
        description="True if the Verdict is a concrete recommendation with a "
        "stated confidence level (high/medium/low)."
    )
    under_word_limit: bool = Field(
        description="True if the draft is under 400 words total."
    )
    passed: bool = Field(
        description="True only if ALL checklist items above are true."
    )
    fixes: list[str] = Field(
        description="Concrete, numbered fix instructions for anything that "
        "failed. Empty list if passed is true."
    )


critic = LlmAgent(
    name="report_critic",
    model=MODEL,
    description="Judges the report draft against Playfield's quality checklist.",
    instruction="""You are a strict editor for Playfield reports. You will be
shown ONE report draft. Judge it against this checklist:

- Every claim cites a review id (e.g. r042) or a doc file name.
- All five sections are present: Question, What players say, What the docs
  say, Timeline check, Verdict.
- The Verdict is an actionable recommendation with a stated confidence level
  (high/medium/low).
- The draft is under 400 words total.

Here is the draft to judge:

{report_draft}

Fill out the structured critique. Set passed to true only if every checklist
item is true. If anything fails, list concrete, numbered fixes the reviser can
directly act on.""",
    output_schema=Critique,
    output_key="critique",
    include_contents="none",  # judge only the draft, never the chat history
)

reviser = LlmAgent(
    name="report_reviser",
    model=MODEL,
    description="Applies the critic's fixes to the report draft, or exits the loop if approved.",
    instruction="""You are revising a Playfield report based on an editor's
structured critique.

Current draft:
{report_draft}

Critique:
{critique}

If the critique's "passed" field is true, call exit_loop immediately and
output nothing else.

Otherwise, rewrite the FULL report, applying every item in the critique's
"fixes" list. Keep the same five-section format. Output only the revised
report — no commentary.""",
    tools=[tools.exit_loop],
    output_key="report_draft",
)

quality_loop = LoopAgent(
    name="quality_loop",
    description="Critiques and revises the report until it meets Playfield's bar.",
    sub_agents=[critic, reviser],
    max_iterations=3,
)


# --------------------------------------------------------------------------
# The pipeline
# --------------------------------------------------------------------------

root_agent = SequentialAgent(
    name="report_pipeline",
    description="Researches a question about Playfield games and produces a structured report.",
    sub_agents=[
        research_team,
        writer,
        quality_loop,
    ],
)