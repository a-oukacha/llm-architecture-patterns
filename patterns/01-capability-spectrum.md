# 01 - The Capability Spectrum

> **The force:** Autonomy <-> Control. The single most consequential architecture decision in any
> LLM system is *how much freedom the model gets* - and almost every failed "AI project" picked
> wrong. This chapter is the decision frame the rest of the catalog hangs from.

## The pattern / the force

There is a spectrum from "model does one bounded thing" to "model decides its own trajectory":

```
LESS autonomy / MORE control                              MORE autonomy / LESS control
│                                                                                     │
▼                                                                                     ▼
Prompt ──▶ Prompt+RAG ──▶ Tool call ──▶ Chained workflow ──▶ Router ──▶ Agent ──▶ Multi-agent
(classify) (answer w/  (one function) (you own the      (model picks  (model     (agents
           context)                    control flow)     the branch)   loops)     coordinate)
```

Every step right adds capability *and* subtracts predictability, auditability, and cheapness. The
job of the architect is to **place each task at the leftmost point on this spectrum that can still
do the job** - and no further right.

**Architect tip:** "agent" is a *cost*, not a *feature*. Every notch right multiplies tokens,
latency, failure modes, and the surface a prompt injection can reach. The teams shipping reliable
LLM systems in production are overwhelmingly running *workflows* (code-orchestrated, model-in-the-
loop), not *agents* (model-orchestrated). Treat "let's build an agent" as a claim that needs to
clear a high bar, not a default.

---

## System design

The four tiers, concretely:

```
TIER 1 - Single call          input ─▶ [LLM] ─▶ output            (classify, extract, summarize, rewrite)
TIER 2 - Augmented call       input ─▶ retrieve ─▶ [LLM] ─▶ out   (RAG Q&A, grounded answers)
TIER 3 - Workflow             YOU write the control flow:
                              step1 ─▶ [LLM] ─▶ branch ─▶ step2 ─▶ [LLM] ─▶ validate ─▶ out
TIER 4 - Agent                THE MODEL writes the control flow:
                              ┌──────────────────────────────┐
                              │  observe ─▶ [LLM decides] ──┐ │
                              │     ▲                       │ │
                              │     └──── tool result ◀─ act │ │   (loops until done)
                              └──────────────────────────────┘
```

The decision matrix - pick the **lowest tier** whose answer to all rows is "yes":

| Question | Tier 1 | Tier 2 | Tier 3 (workflow) | Tier 4 (agent) |
|---|---|---|---|---|
| Steps known in advance? | yes | yes | yes | **no** |
| Need external/fresh data? | no | yes | yes | yes |
| Branching you can enumerate? | none | none | yes | **no - open-ended** |
| Number of model calls | 1 | 1 | few, fixed | **unbounded** |
| Cost / latency | lowest | low | medium | high |
| Auditability | trivial | easy | good | **hard** |
| Recoverable from error? | n/a | retry | retry per step | needs guardrails |

**The "Should I build an agent?" gate** (all four must be true, else drop a tier):
1. **Complexity** - the task is genuinely hard to fully specify in advance.
2. **Value** - the outcome justifies higher cost, latency, and operational weight.
3. **Viability** - the model is actually *capable* at this task class.
4. **Cost of error is bounded** - mistakes are catchable and recoverable (tests, review, rollback).

---

## Architectural discussion: workflow vs agent

This is *the* debate, so it gets the most space.

**The case for workflows (Tier 3).** You own the control flow, so the system is auditable,
testable, cheap, and bounded. Each model call has a narrow job and a validatable output. When it
breaks, you know which step. Most "agentic" business processes - extract -> classify -> enrich ->
decide -> notify - are *fixed pipelines with a model at some steps*, not open-ended exploration. A
workflow expresses that honestly.

**The case for agents (Tier 4).** Some tasks genuinely can't be specified up front: "investigate
why this transaction looks fraudulent," "given this messy document, figure out what it is and
extract the right fields." The set of steps depends on what the model finds along the way. Forcing
that into a fixed pipeline either under-handles cases or explodes into an unmaintainable decision
tree. An agent lets the model discover the path.

**The synthesis - the load-bearing insight:** the question isn't "agent or workflow," it's *"how
much of this task is actually open-ended?"* Most real systems are **a workflow whose steps are
mostly fixed, with one or two genuinely agentic sub-steps embedded.** Don't make the whole system
an agent because one part is exploratory. Wrap the agentic part in a workflow that bounds it
(max steps, budget, a verifier on its output) and keep the rest deterministic.

| | Workflow wins | Agent wins |
|---|---|---|
| Steps | enumerable | discovered at runtime |
| Auditability need | high (regulated) | tolerable / has review |
| Failure cost | high, hard to recover | bounded, recoverable |
| Traffic shape | high-volume, repetitive | low-volume, varied, high-value |
| Default | **start here** | earn your way here |

**Architect tip:** the best agentic architectures are *mostly not agentic.* They're deterministic
shells with small agentic cores. When someone shows you an end-to-end agent for a process that's 80%
fixed, that's not sophistication - it's a fixed pipeline that traded auditability and cost for
nothing. Push the agency down to the smallest sub-task that truly needs it.

---

## Real-world use case: an anti-fraud document-verification flow

The naïve pitch: "an agent that verifies submitted documents for fraud." Run it through the spectrum
instead and it decomposes:

```
[Tier 1] classify document type (ID / payslip / bank statement)      ← single call, strict output
[Tier 1] OCR + structured extraction of fields                       ← single call, JSON schema (ch.03)
[Tier 3] WORKFLOW: cross-check fields against KYC record,            ← code-orchestrated checks,
         run forgery/tamper detectors, validate internal             deterministic, each step logged
         consistency (dates, totals, fonts)
[Tier 4] AGENT (bounded): for the SUSPICIOUS subset only,            ← open-ended investigation,
         investigate anomalies - pull related records, reason        max 8 steps, budget-capped,
         across documents, build a case                              output verified before use
[Tier 3] WORKFLOW: route to human reviewer with the case,            ← deterministic, auditable
         or auto-approve if all checks pass + confidence high
```

Most volume never reaches Tier 4. The agentic spend is concentrated on the 5% of cases that are
actually ambiguous - exactly where open-ended reasoning earns its cost. And every auto-decision
is traceable to deterministic checks, which is non-negotiable in a regulated KYC/AML context.

**Architect tip:** in a decision-critical domain, the agentic part should *build a case for a
human or a deterministic rule*, not *make the final decision*. Autonomy is fine for investigation;
it's dangerous for the irreversible action. Keep the high-stakes decision on a tier you can audit.

---

## Tiered tips

**Senior Dev tip:** before reaching for an agent loop, try a **single call with structured
output and the right context** (ch. 02, 03). Modern models do astonishingly well at "here is the
data, here is the schema, fill it in" - that's a Tier 1 solution to what looks like a Tier 4
problem. The agent loop is often you compensating for a context-engineering failure.

**Senior DevOps tip:** instrument *which tier* each request actually used and *how many model
calls* it took. A request you designed as a 3-step workflow that's averaging 14 model calls is
secretly an agent - and your cost and latency dashboards will show it before your architecture docs
do. Tier drift is a real production phenomenon.

**Architect tip:** write the tier choice down, per capability, with the reason. "Document
classification: Tier 1, because the steps are fixed and we need auditability." This one-line
discipline prevents the slow slide where every feature becomes an agent because agents are exciting.

---

## Senior reflexes

- **First question on any "let's use an LLM here":** "can this be a single call with good context?"
  Start at Tier 1 and move right only when forced. The default is *too low*, not too high.
- **Smell: an agent for a high-volume, repetitive task.** Repetitive = enumerable = workflow.
  High-volume agents are a cost incident waiting to happen.
- **Reflex when a workflow keeps growing branches:** if the decision tree is exploding, *that's* the
  signal a sub-step is genuinely Tier 4 - extract that branch into a bounded agent rather than
  encoding infinite `if`s.
- **Reflex on "the agent is unreliable":** ask what tier the task *needed*. Half the time the fix is
  dropping a tier, not better prompting.

---

## Anti-patterns & smells

- **Agent-washing.** Wrapping a fixed pipeline in an agent loop for the résumé/demo. Costs more,
  audits worse, capability identical. The tell: you can draw the agent's "decisions" as a flowchart
  with no loops - that's a workflow.
- **The God-agent.** One agent with 30 tools meant to do everything. It picks wrong tools,
  burns context, and is impossible to debug. Decompose (ch. 06) or demote to workflow.
- **Tier-4 for the final decision in a regulated flow.** Letting an open-ended agent issue the
  irreversible action (approve the loan, flag the account) with no deterministic gate. Auditors
  will ask "why did it decide this," and "the agent reasoned its way there" is not an answer.
- **Skipping the gate.** Building the agent without honestly checking the four criteria. If the
  cost of error isn't bounded, you don't have an agent - you have an incident generator.

---

## Enterprise-pattern mapping

This *is* the **strategy / orchestration vs choreography** decision from distributed systems, one
layer up. A workflow is **orchestration** - a central coordinator (your code) drives the steps. An
agent is **choreography pushed to an extreme** - the participant (the model) decides what happens
next from local observation. The classic trade-offs carry over exactly: orchestration is auditable
and centrally controllable but rigid; choreography is flexible but emergent and hard to reason
about. What's *new* under LLMs is that the "participant making decisions" is non-deterministic, so
the choreography case (agents) inherits an additional reliability tax that classic event
choreography doesn't have - which is why the bar for going Tier 4 is higher than your instincts
from microservices suggest.

->Next: **[02 - Context Engineering](02-context-engineering.md)** - the discipline that lets you
solve more problems at lower tiers.
