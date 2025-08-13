# 05 - Single-Agent Control Loops

> **The force:** Autonomy <-> Control, inside a single agent. Once you've earned your way to Tier 4
> (ch. 01), *how* the agent loops determines its capability, cost, latency, and how it fails. This
> chapter is the catalog of single-agent loop shapes and when each is worth its tokens.

## The pattern / the force

An agent is a loop: **observe -> decide -> act -> observe**, repeated until done. The model decides;
your harness executes the chosen tool and feeds the result back. The variations differ in *how the
model decides* and *whether it checks its own work*:

```
The base loop (ReAct):
   ┌─────────────────────────────────────────┐
   │  context ─▶ [LLM reasons + picks action] │
   │      ▲                      │            │
   │      │                      ▼            │
   │   observation ◀──── harness runs tool    │
   └─────────────────────────────────────────┘   until: stop_reason == "done"  (or budget hit)
```

The named loop shapes:
- **ReAct** (Reason+Act) - interleave a thought and an action each step. The workhorse.
- **Plan-and-Execute** - plan all steps first, then execute the plan (re-plan if it derails).
- **Reflection / Critic** - after producing output, the agent (or a second pass) critiques and
  revises it.
- **Tree-of-Thought / search** - explore multiple reasoning branches, evaluate, pick the best.

**Architect tip:** the loop shape is a **latency-and-cost lever disguised as a quality knob.**
Reflection roughly doubles cost (generate then critique). Tree-of-thought multiplies it by the
branching factor. Plan-and-execute front-loads a planning call to save flailing later. Pick the loop
by the *value of the task* and the *cost of being wrong*, not by which is most sophisticated. Most
production agents are plain ReAct with a hard step budget.

---

## System design

The harness owns everything around the model's decision - and that's where reliability lives:

```
┌─ AGENT HARNESS (your code - the reliability layer) ──────────────────┐
│  while not done and steps < BUDGET and tokens < BUDGET:               │
│      response = model(context, tools)                                 │
│      if response.is_final:  break                                     │
│      for tool_call in response.tool_calls:                            │
│          validate(tool_call)            ← schema + policy (ch.03,13)   │
│          result = execute(tool_call)    ← sandboxed (ch.13)           │
│          context = append(context, result)   ← manage budget (ch.02) │
│      steps += 1                                                       │
│  verify(final_output)                   ← don't trust the loop (ch.15)│
└──────────────────────────────────────────────────────────────────────┘
```

Decision matrix - which loop:

| Task profile | Loop | Cost multiplier |
|---|---|---|
| Tool-using, path emerges step by step | **ReAct** | ~1× (baseline) |
| Long task with knowable structure | **Plan-and-Execute** | ~1× + one plan call |
| Quality-critical output, errors costly | **Reflection / Critic** | ~2× |
| Hard reasoning, many viable paths | **Tree-of-Thought** | branching factor × |
| High-stakes, must be right | ReAct + **separate verifier** (ch. 15) | ~1.5-2× |

The three things the harness must enforce (the model won't):
1. **Budget** - max steps *and* max tokens *and* max wall-clock. Non-negotiable.
2. **Validation** - every tool call checked before execution (ch. 03, 13).
3. **Verification** - the final output checked before it's trusted (ch. 15).

---

## Architectural discussion: let the model drive vs constrain the loop

**Let the model drive (max autonomy).** Give it the tools and a goal, let it figure out the
sequence. Maximally flexible, handles cases you didn't anticipate, less code. The frontier models
are genuinely good at this. But it's unpredictable, hard to test, can loop or wander, and its cost
is unbounded by construction.

**Constrain the loop (max control).** Cap steps, restrict which tools are available when, force a
plan-then-execute structure, gate certain actions. Predictable, testable, cheaper, auditable. But
rigid - you're re-introducing the workflow you left behind in ch. 01, and you'll fight the model
when reality doesn't match your constraints.

**The synthesis:** **bound, don't script.** Give the model freedom *within hard limits.* It chooses
the path; your harness enforces the budget, the tool-availability policy, the validation, and the
verification. You're not telling it *what* to do step by step - you're defining the *box* it operates
in. The box (budget + validation + verification + sandboxing) is where all your reliability lives;
the freedom inside it is where the capability lives. An agent with no box is a liability; a box with
no freedom is just a workflow.

**Architect tip:** the harness, not the model, is your engineering artifact. You can't unit-test
the model's reasoning, but you *can* test that the budget halts a runaway loop, that an invalid tool
call is rejected, that an unverified output is blocked. Invest your reliability engineering in the
*harness*. "Better prompting" is not a reliability strategy; "the loop physically cannot exceed 10
steps or call `delete_account` without approval" is.

---

## Real-world use case: bounded investigation agent (anti-fraud)

From ch. 01, the suspicious-case investigator. The loop, with the box drawn explicitly:

```
goal: "investigate why transaction T looks fraudulent; build a case"
tools: [query_transaction_history, lookup_entity_graph, check_watchlist, get_device_fingerprint]
box:   max 8 steps · 50k token budget · read-only tools only · output schema = {findings, risk, evidence}

loop (ReAct):
  step 1: reason → query_transaction_history(T)        → 3 prior transactions to same new payee
  step 2: reason → lookup_entity_graph(payee)          → payee linked to 2 flagged accounts (ch.04)
  step 3: reason → check_watchlist(linked entities)    → one near-match
  ...
  step k: reason → "sufficient evidence" → emit structured case (ch.03)

verify (ch.15): a separate pass checks each claimed finding is backed by a tool result it cites
human (ch.09): the verified case goes to a reviewer - the agent never auto-blocks the account
```

The box is what makes this shippable in a regulated context: read-only tools (it can investigate but
not act), a step/token budget (bounded cost, no runaway), a structured verified output (auditable),
and a human gate on the irreversible decision (ch. 09). The autonomy is real - it discovers the
fraud ring path no fixed pipeline would have - but it's autonomy *in a box*.

**Senior Dev tip:** make investigation tools **read-only** and put every *mutating* action
behind a human gate or a deterministic rule. An investigation agent should produce a *case*, not
*pull the trigger*. This single design rule - read to reason, gate to act - eliminates most of the
"the agent did something irreversible and wrong" failure class.

---
