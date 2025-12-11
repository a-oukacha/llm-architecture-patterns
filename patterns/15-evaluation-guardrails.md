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

## Real-world use case: the trust layer for GraphRAG due-diligence

The due-diligence assistant (ch. 04, 06) makes claims that drive compliance decisions. "Plausible" is
not enough - every claim must be *grounded and verifiable*. The eval + guardrail architecture:

```
OFFLINE (deploy gate, ch.11):
   gold set: due-diligence questions + analyst-verified answers + the supporting evidence
   on any model/prompt/index change ─▶ run the suite ─▶ measure:
     • faithfulness - is every claim supported by retrieved evidence? (RAGAS-style)
     • context precision/recall - did retrieval (ch.04) surface the right facts?
     • hallucination rate - claims with NO source → hard fail
     • the sanctions-path test set - does it find known multi-hop exposures?
   regression beyond threshold ─▶ BLOCK the release

ONLINE (request path):
   input guardrail:  injection scan on the dossier content (ch.13), scope check (this analyst's case)
   output guardrail: EVERY claim must cite a retrieved source (ch.04 path); uncited claim ─▶ block
                     faithfulness check (claim ⊆ evidence); fail ─▶ regenerate or flag
   → verified, sourced finding ─▶ human gate for any action (ch.9) ─▶ audit log (ch.10)
```

The faithfulness guardrail - *every claim must trace to a retrieved source or it's blocked* - is what
converts a "plausible AI summary" into an "auditable, evidence-backed finding." It directly attacks
the confidently-wrong failure (ch. 14): an unsupported claim never reaches a human or a decision. In a
domain where a hallucinated adverse-media hit or a missed sanctions path is a serious failure, this
guardrail *is* the product's credibility.

**Senior Dev tip:** for RAG/GraphRAG, **faithfulness-to-retrieved-context is your most important
online guardrail** - measure whether each generated claim is entailed by the evidence you retrieved,
and block/flag claims that aren't. It catches the exact failure mode users can't catch themselves: a
fluent, confident statement the sources don't actually support. Pair it with context precision/recall
(ch. 04) offline so you know retrieval is feeding the generator the right facts in the first place.

---

## Tiered tips

**Senior Dev tip:** build the gold set from **real production failures**, not synthetic
examples. Every time the system gets something wrong in prod, that case becomes a permanent eval
example - so the same failure can never silently regress again. This turns evaluation from a static
test suite into a ratchet that only tightens. Synthetic eval sets miss the weird real inputs; failure-
derived ones are exactly the hard cases.

**Senior DevOps tip:** wire the eval suite into CI/CD as a **release gate** (ch. 11) - a model,
prompt, or index change that regresses the gold set beyond threshold fails the build, same as a unit
test. And run a *subset* continuously in prod as a **drift canary** (ch. 14). Pair the *quality* gate
here with the *performance* gate from kube-vLLM doc 13 (latency/throughput): a change must be *still
fast* and *still right* before it ships. Those two gates are what make model changes routine instead
of terrifying.

**Architect tip:** map guardrails to the **OWASP LLM Top 10** (prompt injection, insecure output
handling, sensitive-info disclosure, excessive agency, etc.) and check coverage deliberately -
they're the canonical risk taxonomy and a clean way to demonstrate diligence to security and
compliance. "Excessive agency" maps to ch. 01/09 (don't let the agent do too much unattended);
"insecure output handling" to ch. 03/13 (validate and sandbox); "prompt injection" to ch. 13
(contain). The Top 10 is a checklist; your patterns are the controls.

---

## Senior reflexes

- **First question before any model/prompt/index change ships:** "did it regress the gold set?" No
  gold set -> you're flying blind on every change. The eval gate is the difference between fearless and
  reckless iteration.
- **Smell: "the output looks good" as the quality bar.** Eyeballing a few examples is not evaluation.
  Confidently-wrong output *looks good* by definition. You need measured faithfulness/accuracy on a
  labeled set, not vibes.
- **Reflex on a RAG/GraphRAG answer:** does every claim cite a source you actually retrieved? Uncited
  claims are hallucination candidates - block or flag them inline on decision paths.
- **Reflex on trusting an LLM-judge score:** what's its agreement rate with human labels on your gold
  set? An uncalibrated judge is an opinion, not a measurement.

---

## Anti-patterns & smells

- **Eval as an afterthought.** Shipping a non-deterministic decision-maker with no measurement of
  whether it's right. The core liability this whole catalog exists to prevent.
- **Vibes-based quality.** "We looked at some outputs, seems good." Confidently-wrong output passes
  the eyeball test. Measure on a labeled gold set.
- **No regression gate.** Changing the model/prompt/index with nothing checking for regressions.
  A "better" model can be quietly worse on your domain; you find out from users.
- **Async-only guardrails on a decision path.** Monitoring harmful output *after* it acted. On a
  consequential path, the guardrail must be inline and block.
- **LLM-judge as ground truth on high stakes.** Letting a non-deterministic judge make the final
  call on an irreversible decision. Calibrate it, use it for scale/triage, gate the decision with
  deterministic checks or a human (ch. 09).
- **No drift canary.** Trusting that the model behaves in prod like it did in eval forever
  (ch. 14). Provider updates regress you silently.

---

## Enterprise-pattern mapping

Offline evaluation is your **automated test suite + CI/CD quality gate**, applied to a probabilistic
system - so "pass/fail" becomes "score vs threshold" and the gold set is your test corpus. Online
guardrails are **input validation + output sanitization + a policy enforcement point (PEP)** in the
request path - the same controls as a WAF or an API guardrail tier, plus content/safety classifiers.
The drift canary is **synthetic monitoring**. LLM-as-judge is **N-version / property-based testing**
with a fuzzy oracle. What's new under LLMs: the system under test is *non-deterministic*, so
correctness is *statistical* (a pass rate, not a green check), and the *oracle* (what's "correct") is
often itself fuzzy - which is why the gold set, calibration, and faithfulness-to-evidence matter so
much more than in deterministic testing, where the oracle is just an `assertEqual`. You can't write
`assert output == expected` against a generator; you measure `faithfulness(output, evidence) > 0.9`
across a corpus. That shift - from binary assertions to statistical, evidence-grounded measurement -
is the architectural adaptation, and it's what makes a regulated LLM system *defensible* rather than
merely *functional*.

->Next: **[16 - Reference Architectures](16-reference-architectures.md)** - assembling the catalog.
