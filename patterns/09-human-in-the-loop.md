# 09 - Human-in-the-Loop

> **The force:** Autonomy <-> Control, resolved by putting a human at the right joint. The art isn't
> "human reviews everything" (that defeats the point) or "full autonomy" (that's the incident) -
> it's placing the human gate at exactly the joints where the cost of being wrong exceeds the cost
> of the interruption. For decision-critical domains, this chapter is the most important in Part B.

## The pattern / the force

Pure autonomy fails on irreversible, high-stakes, or regulated actions; pure manual defeats the
automation. **Human-in-the-loop (HITL)** keeps a human at specific decision joints - approval gates,
escalation paths, confidence-gated autonomy - so the system runs autonomously *where it's safe* and
defers to a human *where it isn't*.

The placement spectrum:

```
   fully manual ◀──────────────────────────────────────────────▶ fully autonomous
        │              │                  │                │            │
   human does all   human approves    human reviews     human handles  human
                    every action      flagged cases     exceptions     never involved
                    (gate)            (confidence-gated) (escalation)
```

**Architect tip:** HITL is a **resource-allocation problem**, not a safety blanket. Human
attention is your scarcest, most expensive resource - spend it where it changes outcomes. The design
goal is to *concentrate* human review on the small set of decisions that are genuinely ambiguous,
irreversible, or high-stakes, and to let the obvious 95% flow through automatically. "A human checks
everything" isn't safe - it's expensive *and* unsafe, because humans rubber-stamp at volume.
Calibrate the gate; don't blanket it.

---

## System design

The patterns, by where the human sits:

```
APPROVAL GATE              CONFIDENCE-GATED              ESCALATION
(before the action)        (route by certainty)          (on exception)

  agent ─▶ propose          agent ─▶ act + confidence       agent ─▶ try
            │                          │                              │
       [human: y/n]            high ──┘    low ──▶ [human]      fail/uncertain ─▶ [human]
            │                    │                  │                    │
       act / abort           auto-execute      human decides       human takes over
```

Decision matrix - which gate, where:

| Action property | Pattern | Human load |
|---|---|---|
| Irreversible + high-stakes | **approval gate** (always ask) | high (every time) |
| Routine but occasionally wrong | **confidence-gated** | low (only low-confidence) |
| Mostly autonomous, rare hard cases | **escalation** | very low (exceptions only) |
| Reversible + low-stakes | **none** (autonomous + audit) | zero |
| Regulated final decision | **approval gate**, non-negotiable | mandatory |

The mechanics that make HITL work in production:
- **The agent pauses and surfaces a decision** (a tool-confirmation event, an interrupt) with enough
  context for the human to decide *fast* - the proposed action, the evidence, the confidence.
- **The human's decision flows back** as a typed event (allow / deny + reason) that the agent
  incorporates (ch. 05's loop, ch. 08's memory).
- **Confidence must be calibrated** - a model's self-reported confidence is notoriously unreliable;
  derive the gate from verifiable signals (ch. 15), not the model saying "I'm sure."

---

## Architectural discussion: where to place the gate (and how much to trust confidence)

**Gate early / gate often (more control).** Put a human before every consequential action. Safest,
fully auditable, the human owns every decision. But it doesn't scale - humans become the bottleneck,
review fatigue sets in, and they start approving without reading (the "rubber stamp" failure, which
is *worse* than automation because it launders an un-reviewed decision as reviewed).

**Gate late / gate rarely (more autonomy).** Let the system act and only involve humans on
exceptions or after the fact. Scales beautifully, humans focus on hard cases. But irreversible
mistakes happen *before* anyone looks, and "we'll catch it in review" doesn't help when the action
already moved money or filed a report.

**The synthesis - the key insight:** gate placement is a function of **reversibility × stakes ×
confidence**, computed *per action*, not a global policy. A reversible low-stakes action: never gate
(autonomous + audit log). An irreversible high-stakes action: always gate, regardless of confidence.
The interesting middle - consequential but recoverable - is where **confidence-gating** earns its
keep: auto-execute when a *calibrated, verified* confidence is high, route to a human when it's low.
The whole game is making that confidence signal trustworthy (ch. 15), because a miscalibrated gate is
worse than no gate - it auto-approves exactly the wrong cases.

| Placement | Scales | Catches irreversible errors | Risk |
|---|---|---|---|
| Before every action | no | yes | rubber-stamping |
| Confidence-gated | yes | only if confidence is calibrated | bad calibration -> wrong auto-approvals |
| Exception/after-the-fact | yes | no (damage done) | irreversible mistakes slip |

**Architect tip:** the trap is trusting the *model's own* confidence. "How sure are you?" asked of
an LLM produces a number that correlates weakly with correctness - models are confidently wrong all
the time. Derive the gate from *verifiable* signals: deterministic check agreement, retrieval support
(ch. 04), a separate verifier's verdict (ch. 15), consistency across samples. Confidence-gating is
only as safe as the confidence is *calibrated*, and self-reported confidence is not calibrated. Build
the signal; don't ask the model for it.

---

## Real-world use case: the KYC/AML decision gate

This is the textbook case where HITL placement is a regulatory requirement, not a design preference.

```
document verification (ch.01) → all checks pass, high VERIFIED confidence
   ├─ reversible + low-stakes (request more info)        → AUTONOMOUS + audit
   ├─ approve onboarding, low risk, all deterministic     → CONFIDENCE-GATED:
   │   checks agree, confidence calibrated-high              auto-approve, fully logged
   ├─ approve onboarding, any check disagrees / medium    → ESCALATION to analyst
   │   risk / agent investigation involved (ch.05)          with the evidence + the agent's case
   └─ file a SAR / block an account / reject               → APPROVAL GATE, ALWAYS:
       (irreversible, regulated, high-stakes)                 a human decides, regardless of confidence
```

The confidence that gates auto-approval is **not** the model's self-report - it's the *agreement of
deterministic checks* plus a verifier (ch. 15). The irreversible regulatory actions (SAR, block) are
*never* auto-executed, no matter how confident anything is, because the cost of a wrong
irreversible-regulated action is unbounded and the regulator requires a human accountable for it.

**Architect tip:** in regulated decisions, the human gate isn't only about *catching errors* -
it's about **accountability**. Regulations often require an identifiable human to be answerable for
the decision. The gate creates the accountable human and the record that they decided. Even if your
model were perfect, you'd keep the gate on irreversible regulated actions for *accountability*, not
*accuracy*. Design the gate to capture *who decided and why*, not just *yes/no*.

---
