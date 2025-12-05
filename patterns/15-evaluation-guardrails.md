# 15 - Evaluation & Guardrails as Architecture

> **The force:** Autonomy <-> Control, resolved by *measurement*. Ch. 14 named the LLM-specific failure
> - confidently wrong - that retries can't fix. This chapter is the answer: **evaluation** (how you
> know it's right) and **guardrails** (what stops it being harmful) are not a testing afterthought,
> they are *architectural components* with a place in the request path and the deploy pipeline. For
> decision-critical domains, this is the chapter that earns trust.

## The pattern / the force

You cannot ship a non-deterministic, sometimes-wrong, partially-trusted component into a consequential
system on hope. You need two architectural capabilities:

1. **Evaluation** - measuring whether outputs are *correct/good*, offline (before deploy) and online
   (in production). This is your test suite, your regression gate, and your quality SLI.
2. **Guardrails** - runtime checks that block *harmful or invalid* outputs and inputs before they
   take effect - the safety controls in the live path.

```
   OFFLINE (deploy pipeline)              ONLINE (request path)
   golden set ─▶ run candidate ─▶ score   input ─▶ [input guardrail] ─▶ [LLM] ─▶ [output guardrail]
            ─▶ gate the release             (injection, PII,            (validate ch.3, safety,
   (don't ship a regression)                policy, scope)               faithfulness) ─▶ act / block
```

**Architect tip:** evaluation and guardrails are **components in your architecture diagram**, not
a QA phase. The eval harness is a deploy-pipeline stage (a gate, like tests). The guardrails are
request-path services (like auth). If they're "something we'll add later," you've shipped an
unmeasured non-deterministic decision-maker - which, in a regulated domain, is the liability you were
hired to prevent. Draw them in from day one.

---

## System design

**Offline evaluation** - the regression gate:
```
   golden eval set (labeled examples + rubric)
        │
   candidate (new model / prompt / config) ─▶ run over the set
        │                                          ▼
   metrics:  task accuracy · RAG faithfulness · context precision/recall (ch.04)
             · hallucination rate · format validity (ch.3) · safety · cost · latency
        │
   compare vs baseline ─▶ GATE: regression > threshold → block the release (ch.11 pipeline)
```

**Online guardrails** - the live path:
```
   request ─▶ INPUT guardrails ──┐ injection detection, PII scrub, policy/scope check, rate (ch.13)
                                 ▼
                              [LLM / agent]
                                 │
            OUTPUT guardrails ◀──┘ schema validity (ch.3), faithfulness-to-context, safety,
                                   PII leak, hallucination check, VERIFICATION (ch.5,14)
                                 │  pass → act      fail → block / regenerate / human (ch.9)
```

Decision matrix - what to evaluate / guard, where:

| Concern | Where | Mechanism |
|---|---|---|
| Is the answer correct? | offline + online | golden set; verifier; deterministic-check agreement |
| Is the RAG grounded? | offline + online | faithfulness / context precision-recall (RAGAS-style, ch. 04) |
| Did it hallucinate? | online | claim-vs-source check; verification pass |
| Valid output shape? | online | schema validation (ch. 03) |
| Prompt injection? | input guardrail | detection + containment (ch. 13) |
| PII leak / safety | input + output | classifiers, redaction, policy |
| Regression on deploy | offline gate | eval suite vs baseline (ch. 11) |
| Drift in prod | online canary | continuous eval on a golden set (ch. 14) |

The "LLM-as-judge" pattern (use with care): use a model to *score* another model's output against a
rubric. Scales evaluation, but the judge is itself non-deterministic - calibrate it against human
labels, use it for *relative* comparison and triage, not as ground truth for high-stakes decisions.

---

## Architectural discussion: how much to gate inline, and can the judge be trusted

**Two debates.**

**Inline guardrails vs async monitoring.** *Inline (block in the path):* output guardrails run
*before* the response acts - nothing harmful escapes, but you add latency to every request and a
guardrail false-positive blocks a good answer. *Async (monitor after):* observe outputs out-of-band,
alert on problems - zero added latency, but harmful output already shipped before you saw it.
**Synthesis:** gate inline by *stakes*. A decision or external-facing action: inline guardrails,
accept the latency - nothing consequential ships unverified. A low-stakes internal suggestion: async
monitoring, keep it fast. The output-guardrail latency is the price of safety on the paths where
safety matters; don't pay it where it doesn't, don't skip it where it does.

**Can you trust LLM-as-judge?** *Yes, it scales:* human eval doesn't scale to every request or every
deploy; a model judge does, and on many tasks it correlates well with human judgment. *No, it's
circular:* you're using a non-deterministic component to validate a non-deterministic component, and
the judge has its own biases and blind spots - trusting it as ground truth on a high-stakes decision
just moves the unreliability. **Synthesis:** LLM-as-judge for *scale and triage* (offline eval over
thousands of examples, online anomaly flagging, relative A/B ranking), **calibrated against a human-
labeled gold set** so you know its agreement rate - but **not** as the final arbiter on an
irreversible high-stakes decision, where you want deterministic checks and/or a human (ch. 09). The
judge filters and ranks; it doesn't get the last word on the consequential call.

| | Inline guardrail | Async monitor |
|---|---|---|
| Harmful output blocked | yes | no (already shipped) |
| Latency cost | per request | none |
| Right for | decisions, external-facing | low-stakes internal |

**Architect tip:** the eval **gold set is a strategic asset** - it's your definition of "good,"
your regression safety net, and your drift detector all in one. Curate it deliberately, version it,
grow it from production failures (every incident becomes a new eval case), and *protect* it. A team
with a strong, domain-specific gold set can adopt new models fearlessly (run the eval, see if it
regresses); a team without one is guessing on every change. In a regulated domain, the gold set is
also your evidence that you *measure* quality - which auditors ask about.

---
