# 08 - Memory & State

> **The force:** Statelessness <-> Continuity. The model is stateless - it remembers nothing between
> calls. Every system that needs continuity (a conversation, an agent across sessions, a
> personalized assistant) must *build* memory around the model. This chapter is the memory-type
> catalog and the state-management patterns that give a stateless component a past.

## The pattern / the force

An LLM call is a pure function: same input, (roughly) same output, **no memory**. Continuity is an
illusion you construct by *re-supplying the right past* on each call (ch. 02). "Memory" is the system
that decides what past to keep, where, and how to retrieve it.

The memory taxonomy (borrowed straight from cognitive architecture, and it's the right model):

```
WORKING memory     - the context window right now           (volatile, ch.02)
SHORT-TERM memory  - recent conversation turns               (this session, verbatim or compacted)
LONG-TERM memory   ┬ EPISODIC  - what happened ("last week the user asked X, we did Y")
                   ├ SEMANTIC  - facts/knowledge ("the user prefers EUR", graph facts, ch.04)
                   └ PROCEDURAL - how to do things (skills, learned workflows)
```

**Architect tip:** "give the agent memory" is not one feature - it's four different problems with
different stores, lifecycles, and failure modes. *Episodic* memory (what happened) wants an append-
only log; *semantic* memory (facts) wants a knowledge graph or vector store; *short-term* wants a
compaction policy; *procedural* wants versioned, governed skill definitions. Conflating them into
one "memory" blob is why naïve memory systems rot - they mix facts, events, and instructions in a
soup that drifts and contradicts itself.

---

## System design

```
   per request, the harness assembles working memory from the tiers:

   [system prompt] + [semantic: relevant facts] + [episodic: relevant past events]
                   + [short-term: recent turns, compacted] + [current input]
                                          ▲
                ┌─────────────────────────┼──────────────────────────┐
        semantic store              episodic store              short-term buffer
        (KG / vector, ch.04)        (event log, files)          (last N turns + compaction, ch.02)
        "the user is a EUR client"  "2026-06-01 reviewed case 42"  "...this conversation..."
                │ written by                │ appended by                │ evicted/compacted by
                extraction + curation       the agent's actions          the context policy
```

Decision matrix - which memory for what:

| Need | Memory type | Store | Retrieval |
|---|---|---|---|
| Coherent within a conversation | short-term | context buffer | already in context |
| Personalization, stable facts | semantic | KG / vector | similarity / graph query |
| "What did we do before?" | episodic | append-only log / files | by recency / relevance |
| Reusable how-to / domain procedure | procedural | versioned skills | loaded when relevant |
| Cross-session continuity | episodic + semantic | persistent store | retrieved per session |

Critical design questions:
- **Write policy** - what gets remembered, decided by whom? (The agent? A curation step? A human?)
- **Retrieval policy** - what past is relevant to *this* call? (The hard part - see ch. 04.)
- **Forgetting / TTL** - what expires? Stale memory is worse than no memory.
- **Conflict resolution** - when memories contradict, which wins? (Recency? Confidence? Source?)

---

## Architectural discussion: agent-managed memory vs system-managed memory

A live design debate as memory tools proliferate.

**Agent-managed memory.** Give the agent read/write tools over a memory store and let *it* decide
what to remember, retrieve, and update (a `memory` tool, a notes file). Flexible, emergent, the agent
curates its own knowledge. But the agent is non-deterministic - it may remember wrong things, fail to
retrieve what it stored, write contradictions, or (under injection) be manipulated into poisoning its
own memory. You've handed a non-deterministic component control over its own state.

**System-managed memory.** Your code owns the memory: a deterministic extraction step writes curated
facts, a deterministic retrieval step (ch. 04) selects relevant past, a TTL/conflict policy governs
it. Predictable, auditable, governable. But rigid - it only remembers what you designed it to, and
the curation logic is now your maintenance burden.

**The synthesis:** **system-managed for facts that matter, agent-managed for scratchpad.** Let the
agent freely use a *working* scratchpad (notes within a task - low stakes, self-serving), but route
anything that must be *correct, persistent, and trusted* (the user's verified KYC facts, a decision
record) through a system-managed, curated, validated pipeline (ch. 03). Memory that drives decisions
is too important to be non-deterministically self-curated. The agent can take notes; it doesn't get
to unilaterally rewrite the record of truth.

| | Agent-managed | System-managed |
|---|---|---|
| Flexibility | high | low |
| Correctness guarantee | none | enforced |
| Auditability | poor | strong |
| Poisoning risk (injection) | high | low |
| Right for | task scratchpad | facts that drive decisions |

**Architect tip:** memory that influences a decision is **system of record**, and systems of
record have owners, validation, audit, and conflict policies - they are not a free-text blob the
model edits at will. In a regulated domain, "the agent remembered the customer was low-risk" is not
an acceptable provenance for a memory; "this fact was extracted from document D, validated against
the ontology, and written on date T" is. Treat decision-relevant memory like data, not like notes.

---

## Real-world use case: cross-session continuity for a due-diligence analyst assistant

An analyst returns to a long-running investigation across days. The assistant must remember the case
*without* re-reading everything (ch. 02) - and the memory must be trustworthy.

```
SEMANTIC (system-managed, system of record):
   the case knowledge graph (ch.04) - entities, relationships, validated facts, each sourced.
   Written by the curated extraction pipeline (ch.03); the assistant READS it, doesn't rewrite it.
EPISODIC (system-managed, append-only):
   "2026-06-01: flagged subsidiary C; 06-03: cleared adverse-media hit M as false positive"
   An auditable activity log - what was done, by whom (analyst or agent), when, why.
SHORT-TERM (compacted):
   the current working session's Q&A, summarized as it grows (ch.02).
PROCEDURAL (versioned skills, ch.07):
   "how we assess sanctions exposure" - a governed, reviewed procedure, not a thing the agent invents.

new session: retrieve relevant semantic facts + recent episodic events for THIS subject
           → assistant resumes with full, trustworthy context, no re-reading the dossier
```

The split is what makes it sound: the *facts* (semantic) are curated and sourced, the *activity*
(episodic) is an immutable audit log, the *procedures* are governed. Nothing decision-relevant is at
the mercy of the agent's self-curation. The analyst gets continuity; the auditor gets provenance.

**Senior Dev tip:** make episodic memory an **append-only event log**, not a mutable summary.
"What happened" should never be silently overwritten - it's your audit trail and your ability to
reconstruct *why* a decision was made (ch. 10's event sourcing). Mutable "memory summaries" lose the
history; append-only logs let you replay it.

---

## Tiered tips

**Senior Dev tip:** retrieval is the hard half of memory - *storing* is easy, *retrieving the
relevant memory at the right moment* is the same problem as ch. 04. An agent that "has memory" but
can't surface the relevant past at the right time has *storage*, not *memory*. Invest in the
retrieval policy, not just the store.

**Senior DevOps tip:** memory needs a **forgetting/TTL policy** as a first-class concern. Stale
facts ("the user lives in Paris" - from two years ago) are worse than no facts because the model
states them confidently. And memory is **PII at rest** - it falls under GDPR/retention rules, needs
redaction support (the right to be forgotten = the ability to delete a memory), and must be access-
controlled per user/tenant (ch. 12). A shared, un-TTL'd, un-redactable memory store is a compliance
incident.

**Architect tip:** separate the four memory types into separate stores with separate lifecycles.
The temptation is one "memory" abstraction; the result is fact/event/instruction soup that contradicts
itself and can't be governed. Distinct stores let you apply the right policy to each - validation on
semantic, immutability on episodic, governance on procedural, eviction on short-term.

---

## Senior reflexes

- **First check on "the agent forgot / contradicted itself":** is it a *write* failure (never
  stored) or a *retrieval* failure (stored, not surfaced)? They have completely different fixes; log
  both sides.
- **Smell: one big "memory" blob.** Facts, events, and instructions mixed together drift and
  contradict. The fix is separation by type, not a bigger blob.
- **Reflex on decision-relevant memory:** ask "what's the provenance?" If the answer is "the agent
  decided to remember it," that memory shouldn't be driving a decision. Route it through curation.
- **Reflex on any persistent memory:** where's the TTL and the redaction path? Memory without
  forgetting is a slowly-rotting, ever-growing liability.

---

## Anti-patterns & smells

- **Memory soup.** One free-text blob holding facts, events, and instructions. Drifts, contradicts,
  un-governable. Separate by type.
- **Agent-curated systems of record.** Letting a non-deterministic agent unilaterally write the
  facts that drive decisions. Plausible-but-wrong memories poison every future decision.
- **No forgetting.** Memory that only grows and never expires. Stale facts stated confidently;
  unbounded cost; compliance liability.
- **Mutable episodic memory.** Overwriting "what happened" with summaries. Loses the audit trail
  and the ability to reconstruct decisions.
- **Shared memory across users/tenants.** One memory store leaking one user's facts into another's
  context. A privacy breach and a side channel (ch. 12).

---

## Enterprise-pattern mapping

This is **state management** and **the read/write store split (CQRS)** applied to a stateless
component. Semantic memory is a **materialized view / knowledge base**; episodic memory is an
**event-sourced log** (ch. 10) - append-only, replayable, the audit trail; procedural memory is
**versioned configuration/code** (ch. 07's skills). The write-policy/retrieval-policy/TTL/conflict-
resolution questions are exactly the questions you answer for any stateful store. What's new under
LLMs: the *consumer* of state is non-deterministic and the *curator* might be too - so "who can write
the system of record" becomes a trust decision, and memory poisoning (via injection, ch. 13) is a
state-corruption attack with no clean analog in a system where only deterministic code writes the
database. The database can now be talked into lying to itself.

->Next: **[09 - Human-in-the-Loop](09-human-in-the-loop.md)**.
