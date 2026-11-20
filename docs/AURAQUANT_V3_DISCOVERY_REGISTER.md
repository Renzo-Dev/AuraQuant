# AuraQuant v3 — Discovery Register and Requirement Migration

**Prepared:** 2026-10-24  
**Purpose:** provenance record for the v3 specification.  
**Status:** complete against the three source files available in this workspace; incomplete against the full software repository because no repository checkout or additional project documents were available.

## 1. Source inventory and evidence boundary

**Naming decision:** the project brand for this specification is now **AuraQuant**. Legacy source filenames (`AuraTrade_TZ_v1.md`, `AuraTrade_TZ_v2.md`, and `AuraTrade_Audit_TZ_v2.md`) are intentionally preserved in this register as source provenance; they have not been renamed or modified.

| Source ID | Actual file found in current workspace | Size observed | Coverage used | Confidence / limitation |
|---|---|---:|---|---|
| SRC-V1 | `/mnt/data/AuraTrade_TZ_v1.md` | 9,808 words; 1,481 lines | Whole file structure and content reviewed; foundational principles, functional scope, architecture, strategy/risk/execution, research, safety, operations, roadmap and repository-state claims | Source document exists here. This is not proof it is the repository's latest v1. |
| SRC-V2 | `/mnt/data/AuraTrade_TZ_v2.md` | 14,277 words; 1,911 lines | Whole file structure and content reviewed, including Part II architectural revision and audit backlog D-01…D-14 | Source document exists here. The document itself warns that code status must be rechecked against the current commit. |
| SRC-AUDIT-V2 | `/mnt/data/AuraTrade_Audit_TZ_v2.md` | 5,473 words; 493 lines | Whole report reviewed: 28 findings, scoring, blockers, contradictions and priority plan | This is an audit of the v2 document. It is not a fresh audit of the current code. |
| REPO | No project repository root or working tree found in common roots searched (`/`, `/mnt`, `/home/oai`, `/openai`, `/tmp`) | N/A | Discovery of available material only | **Not available.** No claims about current implementation, compilation, tests, APIs or deployment are made by this v3 review. |
| DOCS-MISSING | No additional standalone ADR register, engineering principles, roadmap/backlog, Risk Engine spec, execution spec, AI provider docs, test strategy, source code, CI reports or incident runbooks found in searched roots | N/A | Missing-source inventory | These may exist elsewhere; they were not accessible in this workspace. |

### Source-grounded facts vs proposals

- **Source-grounded:** v1 and v2 define a deterministic trading core, separate analysis from execution, no promise of profitability, no blind retries after an uncertain order submit, point-in-time data, risk reservations, backtesting with costs, staged rollout and AI constrained from directly placing orders.
- **Source-grounded:** v2 has both its original 36-section specification and a second 16-section architectural revision, creating overlapping normative statements. The v2 document lists repository audit observations dated 2026-10-24 and defects D-01…D-14, but explicitly says these may have changed since the audited commit.
- **Source-grounded:** the audit of the v2 document scored it 72/100 and identified four critical, fifteen high, eight medium and one low finding.
- **Not established:** current source code contains the modules or defects described in v2; the old audit commit remains current; any test currently passes; any live provider call or live order execution has been verified.
- **Proposed in v3:** modular-monolith-first implementation, one venue/account/instrument profile per initial execution MVP, deterministic baseline before AI, AI shadow-only initially, no leverage or adding to losing positions in the initial live profile, and the exact order/risk/accounting contracts documented below. These remain subject to the explicitly listed owner decisions.

## 2. Source and document migration decisions

| Migration ID | Original requirement or design theme | Source | Previous status | Issue found / why change was required | v3 decision | v3 references |
|---|---|---|---|---|---|---|
| MIG-001 | No profitability promise; evidence-based trading | SRC-V1 §1; SRC-V2 §§1, 38–39 | Keep | Sound principle, but insufficient by itself without test process | Retain as an invariant; require pre-registered hypotheses, independent data, costs and statistical uncertainty | QUANT-001…; §§27–29, 43 |
| MIG-002 | Deterministic execution and probabilistic analysis | SRC-V1 §4; SRC-V2 §4 | Keep / strengthen | Some critical boundaries were described as principles, not executable contracts | Define typed contracts and forbid probabilistic components from owning risk arithmetic or order APIs | FR-001…; AI-001…; §§10–18, 30 |
| MIG-003 | Avoid microservices for their own sake | SRC-V1 §4.6; SRC-V2 §4.6 | Keep / make concrete | No deployment boundary or transactional ownership specified | Modular monolith first; separate processes only for market ingestion, execution isolation or independently scaling workloads when proven necessary | ADR-001; §§8–11 |
| MIG-004 | Multi-asset extensibility | SRC-V1/V2 §6 | Narrow for MVP | A common abstraction cannot erase venue-specific session, margin, contract and accounting semantics | Capability-based instrument/venue contracts; unsupported product types fail closed; one approved venue and product profile for initial live pilot | DATA-001…; EXEC-001…; §§13, 18–20, 24 |
| MIG-005 | Multiple intelligence modules / agents | SRC-V1/V2 §§9–11 | Defer optional agents | Agent count was broader than evidence and creates latency, cost and correlated outputs without demonstrated value | Start with deterministic technical features; optional analyzers are plugins with measured utility; LLM starts in shadow/advisory mode | AI-001…; §§15, 30–31 |
| MIG-006 | Strategy registration and configurable rules | SRC-V1/V2 §12 | Keep / formalize | Need reproducible rule semantics, versioning and idempotency | Immutable strategy versions, typed Candidate Signal, explicit validity/invalidation, deterministic replay contract | STRAT-001…; §§16–17 |
| MIG-007 | Averaging, DCA, pyramiding and position management | SRC-V1/V2 §§13–14, 42 | Split and defer risky mechanisms | DCA, averaging-down and pyramiding are not interchangeable; average entry price does not reduce portfolio risk | Initial MVP: no averaging-down, discretionary DCA or pyramiding in live profile. Each is a separate future policy and must pass portfolio-risk checks | RISK-014…; §§21–23 |
| MIG-008 | Independent Risk Engine | SRC-V1/V2 §§15, 41 | Strengthen | v2 audit C-02: risk logic had no complete formulas, units, missing-data behavior or numerical policy | Define formula family, canonical units, fail-closed policy, atomic reservations and venue capability gates; leave risk appetite as owner-approved configuration | RISK-001…; §18 |
| MIG-009 | Protective exits after entry | SRC-V1/V2 §§14–16, 40 | Strengthen | v2 audit C-03: not fully specified how position coverage is guaranteed when protective order is rejected/unknown | Add protection-coverage invariant, venue-specific adapter requirements, fill-before-protection emergency path and explicit release gate; never claim stop price guarantees fill | EXEC-020…; §§21, 24–26 |
| MIG-010 | Order lifecycle / SubmitUnknown | SRC-V1 §16; SRC-V2 §40 | Strengthen | v2 audit H-02: lifecycle was a list, not a full transition/side-effect contract | Persist intent before I/O; explicit states and transition rules; unknown status holds reservations and blocks exposure increases; reconciliation before resend | EXEC-001…; §§24–26, 52 |
| MIG-011 | Central portfolio and risk reservation | SRC-V2 §§41–42 | Keep / specify concurrency | Multiple strategies could use the same stale free capital unless portfolio admission is atomic | Single authoritative portfolio/risk ledger; serialized or serializable reserve operation; reservation version check before submit | RISK-006…; PORT-001…; §§17–19 |
| MIG-012 | Portfolio and PnL | SRC-V1/V2 §§27, 42 | Strengthen | v2 audit H-04: a universal accounting formula is unsafe across spot, margin, futures and perpetuals | Event/fill ledger with instrument- and venue-specific accounting profile; no unsupported product types in live | PORT-001…; ACCT-001…; §§19–20 |
| MIG-013 | Backtesting with costs | SRC-V1/V2 §17 | Strengthen | v2 audit H-01/H-09: intrabar ordering and execution cost assumptions were under-specified | Event-ordering specification, adverse resolution of ambiguous OHLC outcomes, separate research and final execution-fidelity modes | TEST-001…; QUANT-001…; §§27–29 |
| MIG-014 | Statistical checks and holdout | SRC-V2 §§38–39 | Keep / operationalize | No technical access control around untouched holdout or full experiment registry | Hypothesis registry, explicit experiment count, holdout access role separation, sealed test results, pre-fixed decision criteria | QUANT-001…; §§28–29 |
| MIG-015 | AI confidence, provenance and citations | SRC-V1/V2 §§9–10, 43 | Strengthen | v2 audit H-06/H-07/H-11 and D-03/D-06/D-07/D-09/D-13: sources do not prove claims; model alias may drift; truncated/stale responses | LLM output is untrusted structured evidence; schema/source binding/freshness checks; immutable provider/model/prompt/config IDs; no implicit confidence calibration | AI-001…; §30 |
| MIG-016 | AI provider reliability and costs | SRC-V2 §§10, 32, D-02…D-12 | Keep / add testable behavior | Old audit identified untested active adapter, ignored timeout, absent limits/observability | Per-provider contracts, timeouts, bounded retries, budget reservations, circuit breaker, degraded mode and AI-off switch | AI-010…; COST-001…; §§30, 34–35 |
| MIG-017 | System modes and release stages | SRC-V1/V2 §§18–20, 48 | Reconcile lifecycle | v2 audit M-02/M-03: stage order and system/strategy states overlapped | Separate Deployment Mode, Strategy Lifecycle and Order Lifecycle; gate sequence explicitly stated | OPS-001…; §31, §43 |
| MIG-018 | Observability, audit, DR | SRC-V1/V2 §§21, 24–25, 47 | Strengthen | v2 audit H-12/M-06: metrics listed without quantified profile, alert SLOs, proven recovery | Define audit event envelope, required links, configurable SLO profile, backup/restore evidence and operational runbooks | OPS-001…; NFR-001…; §§33–36, 40, 44 |
| MIG-019 | Security / least privilege | SRC-V1/V2 §§4, 23, 46 | Keep / enforce technically | Narrative prohibitions are insufficient without network/process/API boundary | Execution adapter alone owns venue credentials; AI and strategies run without those secrets; signed/approved release config and guarded Live activation | SEC-001…; §§32, 38–39 |
| MIG-020 | Roadmap in multiple sections | SRC-V2 §§29, 49, 51 | Consolidate | Multiple roadmaps can become competing source of truth | One normative milestone sequence and backlog; other sections link to it | §46–47 |
| MIG-021 | Repository-state and D-01…D-14 findings | SRC-V2 §36; SRC-AUDIT-V2 §§2–8 | Revalidate, do not assume current | Old evidence describes a particular commit and must not silently be treated as current | Record all D-01…D-14 as pending revalidation tasks, not claims of current defects | Review report; backlog BL-001…BL-004 |

## 3. v1/v2 requirement coverage map

This map groups repeated statements into requirement families so that content can be traced without pretending that the sources contained stable IDs they did not contain.

| Legacy source sections | Original requirement family | Migration outcome | v3 requirement family |
|---|---|---|---|
| v1/v2 §§1–4 | Purpose, no profit guarantee, scope, terms, deterministic core and least privilege | Retained and turned into normative invariants | FR-001…FR-008, SEC-001…SEC-007 |
| v1/v2 §§5–7 | Domain architecture, asset types, data quality, timestamps and point-in-time correctness | Retained; venue-specific semantics added | DATA-001…DATA-018, ARCH-001…ARCH-006 |
| v1/v2 §§8–11 | Features, technical/news/fundamental/quant/cross-market/regime intelligence, coordinator | Simplified as optional modules; deterministic algorithms preferred | INTEL-001…INTEL-014, AI-001…AI-012 |
| v1/v2 §§12–14 | Strategy types, averaging, DCA, exits | Formal strategy contract; risky position additions excluded from initial Live profile | STRAT-001…STRAT-014, POS-001…POS-018 |
| v1/v2 §§15–16 and v2 §§40–42 | Risk, reservations, execution, order statuses, position accounting | Expanded into formula set, transition graph, reservation semantics and venue capabilities | RISK-001…RISK-019, EXEC-001…EXEC-027, PORT-001…ACCT-012 |
| v1/v2 §§17–19 and v2 §§38–39, 43 | Backtest, walk-forward, paper/shadow, statistical controls | Formal event model, experiment registry, holdout protection, distinct environments | TEST-001…TEST-020, QUANT-001…QUANT-019, OPS-010…OPS-016 |
| v1/v2 §§20–25 and v2 §§46–47 | modes, audit, UI, security, failures, metrics | Split control-plane/strategy/order states; operational and security controls added | SEC-001…SEC-018, OPS-001…OPS-020, NFR-001…NFR-012 |
| v1/v2 §§26–35, 48–51 | tests, acceptance, roadmap, backlog, ADRs, MVP | One roadmap and requirement-to-test matrix; separate review of current-code evidence | TEST-001…; BL-001…BL-020; ADR-001…ADR-014 |
| v2 §36 and D-01…D-14 | prior code audit findings | Not declared fixed. Carried into a current-commit verification backlog | BL-001…BL-004; AI-010…AI-016; Review §5 |

## 4. Contradiction and ambiguity register

| ID | Conflicting statements / ambiguity | Why it matters | Recommended v3 resolution | Status / owner |
|---|---|---|---|---|
| CON-001 | Multi-asset support target vs one-venue MVP | Venue/account semantics and market calendars differ | Capability-based abstractions, one explicit venue/product profile in the first live release | PROPOSED; owner approves scope |
| CON-002 | AI as possible decision filter vs advisory/shadow-only | AI failure or nondeterminism could change trade eligibility without controlled evidence | AI must be shadow-only in the MVP; any later decision influence requires separate ADR, ablation and gate | PROPOSED; owner approves AI governance |
| CON-003 | Paper, Shadow and AI-enabled Paper stages described in different orders | Similar names can hide different execution models | Backtest → replay → shadow → paper → venue testnet (if useful) → limited live; each has distinct evidence requirements | PROPOSED; engineering/risk owner |
| CON-004 | Global system mode `LIVE_ACTIVE` overlaps strategy lifecycle `LIVE_ACTIVE` | Restart or a strategy state could imply live execution unexpectedly | Separate `DeploymentMode`, `StrategyStatus`, and `OrderStatus` state machines | CONFIRMED in v3 design |
| CON-005 | Average-down/DCA/pyramiding all treated as “adding” | Different triggers and risk dynamics | Separate policies; disable all three in initial live profile | PROPOSED; owner approves strategy scope |
| CON-006 | Generic risk principles vs no approved numerical limits | Cannot decide the amount to trade or pass live gates | Formula engine is specified; numeric risk appetite is versioned configuration and Live blocker until approved | CONFIRMED in v3 design |
| CON-007 | Local state vs exchange state | Local cache may be wrong after timeout/restart | Venue observations + durable fill ledger + reconciliation; mismatch means no-new-risk | CONFIRMED in v3 design |
| CON-008 | Stop level vs actual stop execution | Stop-market has slippage; stop-limit can remain unfilled | No price guarantee; protective coverage and emergency workflow tested per venue | CONFIRMED in v3 design |
| CON-009 | “Source cited” vs claim truth | A real URL may not support the claim or may be adversarial | Source references require exact claim/source linkage and cannot be automatically treated as truth | CONFIRMED in v3 design |
| CON-010 | Reproducible AI vs floating `latest` model aliases | Same prompt may produce different outputs after provider updates | Record immutable model/provider IDs or provider revision where possible, prompt hash and request metadata; non-reproducible providers get an explicit limitation | CONFIRMED in v3 design |
| CON-011 | Multiple roadmap sections | Developers cannot identify authoritative order | §46 is authoritative; backlog in §47 maps to it | CONFIRMED in v3 design |
| CON-012 | General asset model vs unsupported nonlinear products | Risk/PnL formula may be invalid for options or some derivatives | Live capability allowlist; unsupported types rejected before sizing/order | CONFIRMED in v3 design |
| CON-013 | Retries vs idempotency | Blind retry may duplicate order or external side effect | Retry reads/queries state first; order-submit timeout → SUBMIT_UNKNOWN and reconciliation | CONFIRMED in v3 design |
| CON-014 | “Kill everything” vs safely reducing exposure under an unknown state | Sending closes blindly can enlarge/reverse exposure | Kill switch blocks new risk; cancel/flatten actions depend on reconciled position, order state and venue-specific emergency policy | CONFIRMED in v3 design |
| CON-015 | Broad agent catalog vs proof MVP | Multiple agents increase cost, correlated errors and selection bias | Every agent is optional and requires independent incremental-value evidence | PROPOSED; owner approves scope |
| CON-016 | Claimed repository architecture in v2 vs no code available for current inspection | Historical descriptions can be mistaken for current facts | v3 does not claim current code state; current commit audit is an implementation prerequisite | BLOCKED until repo is supplied |

## 5. Audit finding closure matrix (v2 document audit)

“Closed in spec” means the v3 specification addresses the design question; it does **not** mean implemented or tested in code.

| Audit ID | Severity | v2 issue | v3 response | Closure status |
|---|---|---|---|---|
| C-01 | Critical | Scope not closed | MVP profile and blocking ADRs separated; no unsupported silent defaults | CLOSED IN SPEC; OWNER DECISIONS OPEN |
| C-02 | Critical | Risk Engine lacks formulas | Risk formulas, units, data requirements, fail-closed rules and test cases specified | CLOSED IN SPEC; NUMERIC LIMITS OPEN |
| C-03 | Critical | Protective exit after entry undefined | Protection-coverage invariant, fill workflow, failure path and per-venue capability gate added | CLOSED IN SPEC; VENUE VALIDATION OPEN |
| C-04 | Critical | Release gates not fully pass/fail | Named gates, evidence, blockers, owner and rollback requirements defined | CLOSED IN SPEC; STRATEGY THRESHOLDS OPEN |
| H-01 | High | Intrabar backtest ambiguity | Event ordering and adverse resolution for ambiguous bar paths specified | CLOSED IN SPEC |
| H-02 | High | Order states not full transition graph | Transition and side-effect specification added | CLOSED IN SPEC; ADAPTER CONTRACT TESTS OPEN |
| H-03 | High | No capital allocator | Central atomic reservation/admission operation specified | CLOSED IN SPEC |
| H-04 | High | Position/PnL needs venue-specific model | Fill ledger with product-specific accounting profile and restricted MVP | CLOSED IN SPEC; VENUE PROFILE OPEN |
| H-05 | High | Correlation/stress risk not formalized | MVP concentration/scenario risk mandatory; covariance models deferred until data proven | PARTIALLY CLOSED; STRESS SCENARIOS REQUIRE OWNER APPROVAL |
| H-06 | High | AI influence ambiguous | AI shadow-only in MVP; future influence requires ADR and ablation | CLOSED IN SPEC |
| H-07 | High | Source reference doesn't prove truth | claim-to-evidence mapping and untrusted-source semantics specified | CLOSED IN SPEC |
| H-08 | High | Late/out-of-order temporal semantics | event-time/received-time and late-event correction policy specified | CLOSED IN SPEC |
| H-09 | High | Cost robustness lacks criteria | pre-registered stress costs and execution model sensitivity mandated | CLOSED IN SPEC; NUMERIC COST PROFILE OPEN |
| H-10 | High | Holdout lacks access controls | split roles, sealed holdout, experiment registry and audit log specified | CLOSED IN SPEC; TECHNICAL IMPLEMENTATION OPEN |
| H-11 | High | `latest` model alias breaks reproducibility | immutable model/config/prompt provenance and explicit provider limits | CLOSED IN SPEC; PROVIDER CAPABILITY OPEN |
| H-12 | High | No quantitative NFR profile | PROPOSED initial profile, approver and acceptance measurement specified | PARTIALLY CLOSED; TARGETS NEED APPROVAL |
| H-13 | High | Asset scope exceeds risk models | capability allowlist and unsupported-product fail-closed behavior | CLOSED IN SPEC |
| H-14 | High | No AI baseline/ablation protocol | paired baseline vs AI study with independent holdout and cost comparison | CLOSED IN SPEC |
| H-15 | High | Release/config integrity weak | immutable release manifest, protected config, approvals and rollback specified | CLOSED IN SPEC; IMPLEMENTATION OPEN |
| M-01 | Medium | Normative docs duplicated | v3 establishes one authoritative specification and one authoritative roadmap | CLOSED IN SPEC |
| M-02 | Medium | Paper/Shadow sequence ambiguous | stages and execution models made distinct | CLOSED IN SPEC |
| M-03 | Medium | System and strategy lifecycle overlap | three separate state machines defined | CLOSED IN SPEC |
| M-04 | Medium | Property/fuzz/accounting tests absent | property-based, state-machine fuzz and accounting invariants added | CLOSED IN SPEC |
| M-05 | Medium | Legal/data licensing too generic | per-source license/use/retention checklist and owner approval gate added | PARTIALLY CLOSED; LEGAL REVIEW REQUIRED |
| M-06 | Medium | NFR/runbooks/alerts not testable | NFR profile, severity/response/runbooks and DR tests specified | PARTIALLY CLOSED; TARGETS/CHANNELS OPEN |
| M-07 | Medium | Strategy catalog too broad | explicit MVP non-goals and deferred strategies listed | CLOSED IN SPEC |
| M-08 | Medium | No fallback/source freshness thresholds | source precedence and per-data-class freshness policy required | CLOSED IN SPEC; NUMERIC POLICIES OPEN |
| L-01 | Low | Terminology/statuses inconsistent | canonical glossary and separate lifecycle state enums included | CLOSED IN SPEC |

## 6. Discovery exit criteria

| Criterion | Result | Evidence |
|---|---|---|
| Identify actual v1, v2 and v2 audit files in workspace | PASS | File paths and sizes in §1 |
| Review high-level structure and normative content of the three source files | PASS | Sections and migration map in this register |
| Study the 28 audit findings and D-01…D-14 historical code findings | PASS | §§2 and 5; D-01…D-14 are treated as historical claims requiring revalidation |
| Confirm existence of current repository and other engineering docs | NOT MET / BLOCKED | No project working tree or standalone documents found in searched roots |
| Verify current code and run tests | NOT PERFORMED | No source repository was available; no code/test claim is made |
| Produce an exhaustive line-by-line inventory of every sentence in source docs | NOT CLAIMED | This register traces requirement families and substantial design decisions; legacy docs did not have stable requirement IDs |

## 7. Required next inputs from project owner

1. Repository checkout or read-only access to the actual current working tree, including current branch and commit.
2. Any authoritative docs stored outside this workspace: engineering principles, current backlog/roadmap, ADRs, Risk Engine/execution specs, AI provider docs and test reports.
3. Approval of product scope: own account vs SaaS/multi-tenant; first venue, asset type, instruments, bar/tick horizon, long/short/margin permissions.
4. Approval of risk appetite and numerical gates, or explicit risk-owner assignment with deadline.
5. Approval of operational target profile: availability, data freshness, latency, RPO/RTO, retention and monthly operating/AI budget.

**No open decision is silently converted to a confirmed fact in the v3 specification.**
