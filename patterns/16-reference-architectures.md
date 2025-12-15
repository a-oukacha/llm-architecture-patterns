# 16 - Reference Architectures

> **The synthesis.** Two full, end-to-end system designs that assemble the whole catalog into
> coherent platforms - one agentic GraphRAG due-diligence platform, one document-forensics anti-fraud
> pipeline. Each is annotated with the chapter that owns every decision. This is where the patterns
> stop being a list and become an architecture.

## How to use this chapter

Each reference architecture is a *worked assembly*, not a product spec. The point is to see how the
patterns compose - how a tier choice (ch. 01) implies a retrieval paradigm (ch. 04), which implies a
guardrail (ch. 15), which implies a sandbox (ch. 13) - and to give you a template to adapt. Every box
cites the chapter that governs it.

**Architect tip:** notice what these architectures have in common: they are **mostly
deterministic, with small bounded agentic cores, wrapped in verification and human gates, on an
event-driven durable spine.** That shape - not "an agent that does everything" - is what production
LLM systems in consequential domains actually look like. The intelligence is concentrated where it
earns its cost; everything around it is the boring, reliable distributed-systems engineering you
already know. If your architecture is mostly agent, you've inverted it.

---

## Reference Architecture A - Agentic GraphRAG Due-Diligence Platform

**Goal:** answer due-diligence questions about subjects (people, companies) over a private corpus,
with evidence-backed, auditable findings that drive - but don't make - compliance decisions.

```
┌─ CLIENTS: analysts, case-management UI ───────────────────────────────────────────────┐
└───────────────────────────────────┬────────────────────────────────────────────────────┘
                                     │ OpenAI-compatible
┌─ LLM GATEWAY (ch.12) ──────────────▼────────────────────────────────────────────────────┐
│  auth · per-tenant limits (ch.13) · routing (reasoning→frontier, embed→small) ·          │
│  exact+prefix cache (NO semantic cache on findings) · fallback (ch.14) · audit log (ch.10)│
└───────────────────────────────────┬────────────────────────────────────────────────────┘
                                     ▼
┌─ INPUT GUARDRAILS (ch.15,13) ─ injection scan on dossier content · scope = this analyst's case ─┐
└───────────────────────────────────┬────────────────────────────────────────────────────┘
                                     ▼
┌─ ORCHESTRATION: durable workflow (ch.11) on an event-driven saga (ch.10) ────────────────┐
│   supervisor agent (ch.06) decomposes the question ▶ specialist workers:                  │
│     • structure worker   → GraphRAG ownership/control map (ch.04)                          │
│     • sanctions worker    → graph traversal to watchlists, PATH as evidence (ch.04)        │
│     • adverse-media worker → retrieval + summarize                                          │
│   each: bounded ReAct loop (ch.05, budget+step caps) · structured outputs (ch.03) ·        │
│         system-managed semantic memory = the case graph (ch.08, READ not rewrite)          │
└───────────────────────────────────┬────────────────────────────────────────────────────┘
                                     ▼
┌─ OUTPUT GUARDRAILS (ch.15) ─ EVERY claim must cite a retrieved source/path ·               │
│   faithfulness check (claim ⊆ evidence) · uncited claim → block ─────────────────────────┐ │
└───────────────────────────────────┬──────────────────────────────────────────────────────┘ │
                                     ▼                                                          │
┌─ HUMAN GATE (ch.09) ─ verified, sourced finding → analyst; irreversible regulated actions    │
│   (SAR/block) ALWAYS human-decided, never auto ─────────────────────────────────────────────┘
                                     ▼
┌─ KNOWLEDGE LAYER: Neo4j + RDF/OWL/SHACL (ch.04) · ingestion: extract→SHACL-validate→graph (ch.03)│
│  · vector store for passages · index freshness SLO ─────────────────────────────────────────────┘
┌─ PLATFORM: served on kube-vLLM (self-hosted) + external API via gateway · OTel tracing (ch.13) ──┐
│  · event-sourced audit log = the "why" for every finding (ch.10) · eval gold set + drift canary  │
│    gates every model/prompt/ontology change (ch.15) ─────────────────────────────────────────────┘
```

**Why each consequential choice:**

| Decision | Chapter | Reason |
|---|---|---|
| GraphRAG, not vector RAG | 04 | questions are multi-hop ("exposure *via* subsidiaries") |
| Supervisor-worker, not one agent | 06 | distinct domains (structure/sanctions/media); auditable |
| Bounded agents, not free agents | 05 | regulated; cost and blast radius must be bounded |
| Faithfulness guardrail (cite-or-block) | 15 | a finding without evidence is a liability |
| Human gate on SAR/block | 09 | irreversible + regulated -> accountability, never auto |
| No semantic cache on findings | 12 | "similar question" != "same subject's answer" - correctness bug |
| Event-sourced audit log | 10 | "why was this flagged?" must be replayable for audit |
| Eval gate on ontology/model change | 15 | a "better" model can regress sanctions-path recall |

**Architect tip:** the load-bearing decision is "the agent produces an *evidence-backed case for a
human*, never the final regulated decision" (ch. 01, 09). Everything else - GraphRAG, faithfulness
guardrails, the audit log - exists to make that case *trustworthy and auditable*. Get that boundary
right and the rest follows; get it wrong (let the agent decide) and no amount of pattern-stacking
saves you.

---
