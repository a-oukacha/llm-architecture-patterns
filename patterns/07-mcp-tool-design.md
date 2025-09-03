# 07 - MCP & Tool/Skill Design

> **The force:** Trust <-> Power, and Coupling <-> Cohesion at the tool boundary. Tools are how an
> agent touches the world; **MCP (Model Context Protocol)** is the standard wire for exposing them.
> The design of your tool surface determines what the agent can do, what it can do *wrong*, and how
> hard it is to govern. This is an interface-design chapter wearing an LLM hat.

## The pattern / the force

An agent's power comes entirely from its **tools** - functions it can call to read or change the
world (ch. 03 gave them typed schemas). Two design problems:

1. **What's the right tool surface?** Granularity, naming, descriptions, how many - a classic API
   design problem, now with a non-deterministic caller that reads your descriptions to decide.
2. **How do you expose tools as a reusable, governable capability?** **MCP** standardizes this: a
   server exposes **tools** (callable functions), **resources** (readable data), and **prompts**
   (reusable templates) over JSON-RPC, so any MCP-aware client/agent can discover and use them.

```
        ┌─ Agent / LLM client ─┐         MCP (JSON-RPC over stdio / HTTP)
        │  discovers + calls    │◀────────────────────────────────────────┐
        └───────────────────────┘                                          │
                                                            ┌─ MCP server ─┴────────────┐
   capabilities a server exposes:                           │  tools:     create_ticket │
     • tools     - functions the agent can call             │  resources: customer_data │
     • resources - data the agent can read                  │  prompts:   triage_template│
     • prompts   - reusable prompt templates                └───────────────────────────┘
```

**Architect tip:** MCP is **the USB-C of agent capabilities** - a standard plug so a tool you
build once is usable by any agent, and a tool someone else builds is usable by yours. That's
genuinely valuable (no more N×M bespoke integrations), but the standardization makes *governance*
the architecture problem: a uniform way to plug in capabilities is a uniform way to plug in *risk*.
The interesting design work moves from "how do I wire this tool" to "which tools, with what
authority, behind what boundary" (ch. 13).

---

## System design

Tool granularity is the central design axis:

```
COARSE (bash / "do anything")          FINE (one dedicated tool per action)
   agent ─▶ run("...arbitrary...")        agent ─▶ send_email(to, subject, body)
   • max flexibility                      • max governability
   • harness sees opaque strings          • harness sees typed, gateable args
   • can't gate, audit, or render         • can gate (ch.09), audit, rate-limit, render
   • one prompt-injection = anything       • blast radius = that one tool
```

Decision matrix - coarse vs dedicated tool:

| Factor | Use bash/coarse | Use a dedicated tool |
|---|---|---|
| Action is hard to reverse | - | **yes** (gate it, ch. 09) |
| Needs approval / audit | - | **yes** |
| Needs custom UI rendering | - | **yes** (e.g. ask-the-user) |
| Read-only, exploratory, low-stakes | yes (breadth) | optional |
| Security boundary matters | - | **yes** (typed, scopable) |

MCP capability types and when to use which:

| MCP capability | Use for | Note |
|---|---|---|
| **Tool** | actions the agent *takes* | typed input schema (ch. 03); the gateable unit |
| **Resource** | data the agent *reads* | pulled into context (ch. 02); no side effects |
| **Prompt** | reusable templates the user/agent invokes | parameterized, server-owned |

MCP auth pattern (security-critical): the **server URL is declared on the agent; the credentials
live in a separate vault**, injected at the egress boundary - the agent's sandbox never sees the
secret (ch. 13). This split is the whole point: capability declaration is reusable and shareable;
credentials are scoped, rotatable, and never in a prompt.

---

## Architectural discussion: broad bash tool vs curated dedicated tools

A sharp, consequential debate.

**One broad tool (bash, code execution, "do anything").** Maximum capability with minimum tool
design - the agent can accomplish almost anything by composing shell/code. Fewer tools to maintain,
handles cases you didn't foresee. This is how the most capable coding agents work. But the harness
sees only opaque command strings: it can't gate a `curl -X POST` differently from an `ls`, can't
render an action for approval, can't cleanly audit, and *one prompt injection can do anything the
shell can do* (ch. 13).

**Many dedicated tools (curated surface).** Each action is a typed tool the harness can intercept,
validate, gate, rate-limit, render, and audit. Hard-to-reverse actions sit behind approval (ch. 09);
the security boundary is explicit per tool. But it's more design and maintenance work, and it caps
the agent at the actions you anticipated - it can't improvise.

**The synthesis:** **breadth for reading, dedicated tools for the security boundary.** Start with a
broad/coarse tool for low-stakes, read-only, exploratory breadth - then *promote to a dedicated tool*
every action that crosses a security boundary, needs approval, needs audit, or needs special
rendering. The promotion criterion is **reversibility**: a hard-to-reverse action (send money,
delete data, post externally) must be a dedicated, gateable tool - never reachable through an opaque
bash string. Read broadly; act narrowly and explicitly.

| | Broad bash | Dedicated tools |
|---|---|---|
| Capability | maximal | bounded to designed actions |
| Governability | poor (opaque) | strong (typed, gateable) |
| Injection blast radius | huge | per-tool |
| Maintenance | low | higher |
| Right for | read-only breadth, dev agents | irreversible/regulated actions |

**Architect tip:** the promotion rule - "reversibility decides whether an action gets its own
tool" - is the single most useful tool-design heuristic. `read_file` through bash? Fine.
`transfer_funds` through bash? Never - that's a dedicated, schema-validated, human-gated,
audited tool, because when (not if) a prompt injection hits, the blast radius is exactly the set of
dedicated dangerous tools, and you want that set small, explicit, and individually guarded.

---
