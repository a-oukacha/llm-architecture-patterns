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

## Tiered tips

**Senior Dev tip:** the agent must pause cleanly and present the human a *decision-ready*
package - the proposed action, the evidence, the confidence, and the *recommended* choice - not dump
its raw trajectory. A human approving 200 cases a day needs to decide in seconds; surface the
signal, hide the reasoning unless they drill in. A good gate makes the human fast *and* informed.

**Senior DevOps tip:** instrument the gate - approval rate, denial rate, time-to-decision,
override rate. A 99% approval rate means the gate is theater (rubber-stamping) - either the cases
routed there are too easy (raise the auto-threshold) or the humans aren't really reviewing (UX
problem). A gate nobody ever denies at isn't a control; it's a latency tax. The override/denial rate
is the gate's actual signal-to-noise.

**Architect tip:** design the **handback** as carefully as the handoff. When a human takes over,
how does control return to the system? When the agent waits on approval, what's the timeout and the
default (fail-closed for dangerous actions, ch. 14)? A HITL system that deadlocks waiting for a human
who went to lunch is its own outage. The pause must be resumable, timeout-bounded, and durable
(ch. 11).

---

## Senior reflexes

- **First question per action:** "reversible? high-stakes? how trustworthy is the confidence?"
  Those three answers place the gate. Irreversible + high-stakes = always gate, full stop.
- **Smell: the model's self-confidence driving a gate.** "The agent was 90% sure" is not a
  calibrated signal. If auto-approval keys off model self-report, it's auto-approving the confidently-
  wrong cases. Replace with a verifiable signal.
- **Reflex on a high approval rate:** the gate is probably theater. Tighten what gets auto-approved
  or fix the review UX - a never-denied gate is laundering, not control.
- **Reflex on any human gate:** what happens on timeout? Dangerous action -> fail closed (don't act).
  Reversible action -> maybe proceed and flag. Decide it explicitly, or the deadlock is your default.

---

## Anti-patterns & smells

- **Rubber-stamp gate.** Routing so much (or presenting so poorly) that humans approve without
  reading. Worse than autonomy - it launders un-reviewed decisions as reviewed.
- **Self-confidence gating.** Auto-executing on the model's own "I'm sure." Auto-approves exactly
  the confidently-wrong cases. Use verifiable confidence (ch. 15).
- **Autonomy on the irreversible.** Letting the agent take the regulated, irreversible action
  without a human. The unbounded-cost failure mode; also usually non-compliant.
- **The deadlocking pause.** A gate with no timeout and no default. The agent (and the case)
  hangs forever waiting on a human. Bound it and define the fail-direction.
- **Dumping the trajectory on the reviewer.** Making a human read the agent's raw chain-of-thought
  to decide. Surface a decision-ready package or the gate becomes the bottleneck.

---

## Enterprise-pattern mapping

HITL is the **approval workflow / maker-checker (segregation of duties)** control from enterprise
systems, plus **circuit-breaker-to-human** failover (ch. 14). Confidence-gating is **risk-based
routing** (the same logic as fraud-scoring thresholds that auto-clear low-risk and route high-risk to
review - which is literally the user's domain). The handback/timeout design is **saga compensation and
timeout handling** (ch. 10, 11). What's new under LLMs: the thing being gated is a *non-deterministic*
proposal, and the confidence signal you'd normally trust (a deterministic rule's certainty) is now a
model's unreliable self-assessment - so the maker (the model) can't be trusted to report its own
certainty, which is why the *checker* side and the *verifiable-confidence* engineering (ch. 15) carry
more weight here than in a classic maker-checker flow where the maker at least fails honestly.

->Next: **[10 - Event-Driven, Sagas & CQRS](10-event-driven-sagas.md)** - Part C, the systems layer.
