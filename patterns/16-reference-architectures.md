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

## Reference Architecture B - Document-Forensics Anti-Fraud Pipeline

**Goal:** verify attacker-supplied documents for fraud at volume, auto-clearing the obvious and
escalating the suspicious - where the *input is adversary-controlled*, so security is paramount.

```
┌─ INGRESS: submitted document (UNTRUSTED - attacker-controlled) ───────────────────────────┐
└───────────────────────────────────┬────────────────────────────────────────────────────────┘
                                     ▼  command: ProcessSubmission  (ch.10 - NOT a blocking call)
┌─ EVENT-DRIVEN SAGA on durable execution (ch.10, 11) - survives crashes, idempotent steps ──┐
│                                                                                              │
│  ┌─ SANDBOXED ANALYSIS: per-submission disposable microVM (Firecracker, ch.13) ───────────┐ │
│  │  deny-by-default egress (internal API only) · no secrets inside (vault@egress, ch.07)   │ │
│  │   step: classify doc type           (Tier 1, ch.01 - single call, strict output ch.03)   │ │
│  │   step: OCR + extract fields         (Tier 1 - JSON schema ch.03)                          │ │
│  │   step: forgery/tamper CV models     (deterministic - fonts, metadata, pixel)             │ │
│  └──────────────────────────────────────────────────────────────────────────────────────────┘ │
│   step: cross-check vs KYC graph (ch.04) → GraphUpdated  (compensatable, ch.10)              │
│   step: deterministic risk rules + model score (ch.14 - model AUGMENTS rules, FAIL CLOSED)   │
│                                                                                              │
│   ┌─ for the SUSPICIOUS subset only: bounded investigation AGENT (Tier 4, ch.05) ─────────┐  │
│   │  read-only tools · budget+step caps · builds a CASE, takes no action · sandboxed (13)   │  │
│   └──────────────────────────────────────────────────────────────────────────────────────┘  │
└───────────────────────────────────┬────────────────────────────────────────────────────────┘
                                     ▼
┌─ DECISION ROUTING (ch.09) ─ confidence-gated by DETERMINISTIC-check agreement (NOT model self-conf)│
│   all checks agree + low risk      → AUTO-CLEAR + audit (the 90% - autonomous, fail-closed)        │
│   any disagreement / medium risk   → ESCALATE to analyst with the agent's case                      │
│   high risk / file SAR / block      → APPROVAL GATE, always human + irreversible (ch.09)             │
└───────────────────────────────────┬────────────────────────────────────────────────────────┘
                                     ▼
┌─ PLATFORM: event-sourced log = audit trail (ch.10) · OTel trace per submission (ch.13) ·          │
│  eval gold set built from past fraud cases gates every model change (ch.15) · drift canary (ch.14) │
│  · DLQ for poison documents · per-tenant budgets (ch.14) ─────────────────────────────────────────┘
```

**Why each consequential choice:**

| Decision | Chapter | Reason |
|---|---|---|
| Command + saga, not blocking API | 10 | long-running, multi-step, must survive crashes |
| Per-submission disposable microVM | 13 | input is attacker-controlled - contain RCE/exfil/injection |
| No secrets in sandbox, egress-locked | 07,13 | a subverted agent can't exfiltrate or phone home |
| Most steps Tier 1, agent only for suspicious | 01 | concentrate cost/agency where it earns; auto-clear the 90% |
| Model augments deterministic rules | 14 | decision path -> deterministic floor, fail closed |
| Confidence = deterministic-check agreement | 09 | model self-confidence is uncalibrated; don't gate on it |
| Investigation agent is read-only, builds a case | 05,09 | read to reason, gate to act - never auto-irreversible |
| Eval gold set from past fraud cases | 15 | the hard real cases; regression-proof the detector |

**Senior DevOps tip:** this pipeline's defining property is **disposability under adversarial
input** - every submission gets a fresh microVM that's destroyed after, so a malicious document can't
contaminate the next submission or accumulate a foothold (ch. 13). Combined with deny-by-default
egress and no in-sandbox secrets, even a document that fully subverts the analysis can, at worst,
produce a *flagged case a human rejects* and an audit entry. That containment is what makes it safe to
run attacker-controlled input through LLM-driven analysis at volume.

---

## The shared blueprint (what both have in common)

Strip away the domains and the same skeleton remains - this is the *general* production LLM
architecture:

```
   gateway (policy, routing, cache, ch.12)
      ▼
   input guardrails (ch.13,15)
      ▼
   durable event-driven orchestration (ch.10,11)   ← the deterministic spine
      ├─ mostly deterministic / Tier-1 steps (ch.01,03)
      └─ small BOUNDED agentic cores where truly needed (ch.05,06)   ← intelligence, concentrated
      ▼
   output guardrails + verification (ch.15)
      ▼
   human gate on the irreversible/regulated (ch.09)
      ▼
   event-sourced audit log (ch.10) · eval gate + drift canary (ch.14,15) · OTel tracing (ch.13)
   on a serving substrate (kube-vLLM) + external models via the gateway
```

**Architect tip:** if a stakeholder's "AI architecture" doesn't have most of these layers - if
it's "call the model and use the answer" - it's a demo, not a production system for a consequential
domain. The gateway, the guardrails, the durable spine, the human gate, the audit log, and the eval
gate are not gold-plating; they are the difference between a system you can *defend* (to users, to
auditors, to your own on-call) and one that will eventually make a confident, unaudited, irreversible
mistake. The patterns in this catalog are the answer to "what does it take to be trusted with a
decision."

---

## Where to go from here

This catalog covers the architecture layer. Natural next investments, in rough order for a maturing
LLM platform:

1. **Deepen evaluation** (ch. 15) - a rich, domain-specific gold set and continuous online eval is
   the highest-ROI maturity investment; it's what lets you adopt models and ship changes fearlessly.
2. **Harden the agentic cores** (ch. 05, 13) - as agents take on more, the sandboxing, verification,
   and budget discipline are what keep "more capable" from meaning "more dangerous."
3. **Unify the model gateway** (ch. 12) - front self-hosted *and* external models behind one seam so
   model choice becomes a config/cost decision, not an architecture one.
4. **Pair with the serving substrate** - this catalog's architecture runs on the infrastructure in
   the companion **[kube-vLLM](/)** livret; the two together are the full stack, infra to application.

**Architect tip:** the end state is that **building an LLM-backed feature stops being a research
project and becomes assembling known patterns** - pick the tier (ch. 01), the retrieval paradigm
(ch. 04), the gates (ch. 09, 15), the spine (ch. 10, 11), the containment (ch. 13). When your team
reaches for *patterns* instead of reinventing the wiring each time, you've built an engineering
discipline around LLMs instead of a pile of demos. That discipline - the distributed-systems
architect's discipline, pointed at a new kind of component - is the whole point of this catalog.

---

*End of the catalog. Use the sidebar to revisit any pattern, or `Search the catalog...` to jump to a
force, pattern, or term. The companion infrastructure series is **[kube-vLLM](/)**.*
