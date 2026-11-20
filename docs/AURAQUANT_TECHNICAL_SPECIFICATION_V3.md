# AuraQuant Technical Specification v3.0

**Document ID:** AQ-SPEC-003  
**Version:** 3.0.0  
**Date:** 2026-10-24  
**Status:** `PROPOSED — normative design baseline; owner decisions remain open`  
**Supersedes:** AuraTrade_TZ_v1.md and AuraTrade_TZ_v2.md for new implementation work, after owner acceptance. The source documents remain unchanged.  
**Companion documents:** `AURAQUANT_V3_REVIEW.md`, `AURAQUANT_V3_DISCOVERY_REGISTER.md`  
**Repository status:** This file was produced in the available workspace; the actual project repository was not available for this task. It is not yet committed to the project repository.

> **Normative language.** “MUST”, “MUST NOT”, “SHOULD”, “SHOULD NOT”, and “MAY” define requirement strength. A requirement marked `PROPOSED` is not approved policy until the named owner accepts it. A requirement that depends on an open ADR MUST NOT be silently inferred by implementation. If required information is unknown, stale, inconsistent, or unsupported by the selected venue, the default is to reject the action or block additional risk.

---

## 1. Executive Summary

AuraQuant is a research, market-analysis, portfolio-risk and algorithmic-execution platform. It must be able to reproduce why a trade was considered, prove which data was available at the decision time, enforce one shared risk budget across all strategies, and recover safely from ambiguous external operations. Profitability is not promised. No AI module, backtest or isolated performance statistic constitutes evidence of a durable trading edge by itself.

The recommended implementation is a **modular monolith first**, with strict domain interfaces and a small number of separately isolated processes only where needed for market ingestion, execution credentials, or workload isolation. Use one authoritative transactional ledger for decisions, risk reservations, order intents, fills and position/accounting projections. Do not introduce a distributed service per analytical “agent”.

The initial proof-of-correctness MVP is intentionally narrow:

- one explicitly approved venue/account/product profile;
- one asset class and a small allowlist of instruments;
- one deterministic, versioned baseline strategy;
- no leverage, shorting, options or unsupported nonlinear instruments in the first live profile;
- no averaging-down, scheduled DCA or pyramiding in the first live profile;
- central risk checks and atomic reservations before order submission;
- a durable execution state machine and reconciliation before retry;
- point-in-time backtesting with conservative execution assumptions;
- Shadow/Paper stages before any human-approved Limited Live;
- AI disabled by default for trade eligibility, sizing and execution; optional AI starts in shadow/advisory mode.

This profile is a **recommendation (`PROPOSED`)**, not a claim that the project owner has already selected a venue or approved the risk policy. Live trading remains prohibited until the applicable ADRs, numerical risk limits, venue-specific accounting/stop behavior, and release gates are approved and demonstrated.

### 1.1. Product outcomes

- **Correctness:** data lineage, state transitions, sizing, risk checks and accounting can be replayed deterministically.
- **Safety:** no strategy or AI model can bypass Risk Engine; concurrent strategies cannot spend the same free capital twice; uncertain orders cannot be blindly resubmitted.
- **Evidence:** strategies are evaluated against baselines with costs, out-of-sample testing, uncertainty estimates and control for selection bias.
- **Operability:** faults lead to explicit degraded/no-new-risk modes; operators have actionable alerts and tested recovery procedures.
- **Economics:** every external data and AI call has a budget and measured utility; expensive modules are optional and removable.

### 1.2. Non-promises

AuraQuant does not guarantee profit, fill price, prediction accuracy, uninterrupted exchange availability, or the future persistence of any statistical relationship. Stop orders do not guarantee their trigger price as a fill price. Paper Trading is not equivalent to real execution. Backtest results are conditional on data and simulation assumptions.

## 2. Objectives and measurable success criteria

The platform succeeds when the team can demonstrate a complete, reproducible, non-live trading cycle, reconcile simulated state, and show that critical safety invariants hold under failures. Strategy profitability is a separate evidence question and is not a software acceptance criterion by itself.

| Objective | Evidence | Gate |
|---|---|---|
| Correct point-in-time data | Dataset manifest, source timestamps, late-data tests and a no-look-ahead test suite | Data Trust Gate |
| Reproducible baseline | Same code/data/config reproduce the same signals and accounting within documented deterministic bounds | Backtest Gate |
| Atomic capital/risk admission | Concurrent test proves aggregate reservations never exceed configured limits | Risk Gate |
| Safe ambiguous order submit | Simulated accepted-but-unacknowledged order is discovered by reconciliation and never duplicated | Execution Gate |
| Position/PNL correctness | Venue-profile fixtures and ledger invariants pass, including partial fills and fees | Accounting Gate |
| Honest strategy evaluation | Pre-registered hypothesis, baseline, costs, independent test or documented inconclusive result | Quant Gate |
| Observable degraded operation | Alert/runbook exercise for stale data, mismatch, venue outage, risk engine failure and emergency stop | Operations Gate |
| AI incremental usefulness | Paired baseline-vs-AI study on untouched data; cost/latency and quality are reported | Optional AI Gate |
| Live readiness | All mandatory gates pass, approved numerical limits are active, operator/risk owner signs release manifest | Limited Live Gate |

`NFR-*` and `QUANT-*` requirements further define quantitative measures. Exact values that depend on venue, account size, strategy horizon or business budget remain `PROPOSED` and must be approved before the corresponding gate.

## 3. Scope and Non-Goals

### 3.1. In scope

- market connectivity and instrument metadata;
- normalized market events and point-in-time storage;
- deterministic features and optional analysis modules;
- versioned strategies and candidate signals;
- central portfolio/risk admission and atomic reservations;
- position management and product-specific accounting;
- durable order intents, order lifecycle, venue adapters and reconciliation;
- research/backtest/replay/shadow/paper/live separation;
- AI provider abstraction, output validation, budget controls and audit metadata;
- security, observability, release management and disaster recovery requirements.

### 3.2. Non-goals for the initial MVP

- high-frequency trading or microsecond latency guarantees;
- universal support for every asset class through one generic PnL/risk formula;
- autonomous AI research-to-Live deployment;
- AI-generated direct order execution or possession of venue credentials;
- martingale, unlimited averaging-down, unbounded pyramiding or automatic deposit/withdrawal;
- automatic Live activation based solely on profit metrics;
- customer-funds custody, multi-tenant SaaS, advisory/discretionary services, or broad market coverage before a product/legal model is approved;
- any promise that strategy alpha or AI uplift exists before evidence is obtained.

### 3.3. MVP acceptance boundary

MVP completion means the selected approved profile can run deterministic research, historical simulation, risk evaluation, durable paper execution and reconciliation, with operational safety evidence. It does **not** automatically include permission to send real orders. Live permission is a separate gate.

## 4. Terms and Definitions

- **Observation:** timestamped measured value or externally published item, with source and quality metadata.
- **Feature:** deterministic derived value with formula version and input lineage.
- **Scenario:** conditional narrative/quantitative description of a possible market path, not an order instruction.
- **Forecast Estimate:** an empirically evaluated distribution or prediction on a specified horizon; only valid where calibration and validation exist.
- **Hypothesis:** pre-registered, falsifiable proposition about strategy behavior, before final holdout evaluation.
- **Signal Candidate:** deterministic strategy output proposing an action but not authorizing it.
- **Decision:** result of the deterministic eligibility, freshness, portfolio and risk pipeline.
- **Risk Verdict:** allow/deny/allow-reduced result with policy version, reasons, measurements and reservation instruction.
- **Order Intent:** durable internal request to create, amend or cancel an external order.
- **Venue Order:** exchange/broker order identified by internal and venue IDs.
- **Fill:** execution event with quantity, price, fee, liquidity metadata where available and venue timestamp.
- **Reservation:** risk/capital allocation held for a proposed or outstanding order so that concurrent strategies cannot over-allocate.
- **Reconciliation:** comparison of internal projections with venue balances, positions, open orders and fills, followed by explicit resolution of differences.
- **Point-in-time (PIT):** data is used only from the time it became available to the trading process, not merely from the event date eventually recorded.
- **Protected Position:** a position for which the required protective exit has been acknowledged and its remaining quantity/coverage is known under the selected venue contract. “Protected” does not mean guaranteed fill.
- **No-New-Risk:** state prohibiting operations that may increase stressed loss or exposure; risk-reducing actions may be allowed only after the position/order state is sufficiently known.
- **Research Holdout:** evaluation data inaccessible to routine strategy tuning and used only under a controlled release protocol.

## 5. Architectural Principles

- **ARCH-001 — Deterministic financial core.** Sizing, precision, reservations, state transitions, fees, position quantities, and risk verdicts MUST use deterministic code, not LLM-generated arithmetic. *Acceptance:* fixed fixture inputs yield fixed outputs and pass reference-value/property tests.
- **ARCH-002 — Separation of authority.** Analytics propose; Strategy Engine produces candidates; Decision/Risk controls eligibility; Execution alone talks to the venue. No upstream module can skip a downstream control. *Acceptance:* dependency and integration tests prove order creation fails without a current approving verdict and reservation.
- **ARCH-003 — One shared capital truth.** Strategies MUST NOT independently allocate the same free capital. *Acceptance:* concurrent reservation test keeps aggregate exposure inside limits.
- **ARCH-004 — Fail closed for new risk.** Missing/stale market data, unknown order status, account mismatch, invalid risk config, or unavailable mandatory Risk Engine blocks risk-increasing actions. *Acceptance:* each condition is tested as a denial path.
- **ARCH-005 — No blind external retries.** An uncertain order submit transitions to `SUBMIT_UNKNOWN` and requires reconciliation before a new submit attempt. *Acceptance:* accepted-but-response-lost fixture produces no duplicate external order.
- **ARCH-006 — Point-in-time evidence.** Every backtest/decision links to the exact data/features/config/code version used. *Acceptance:* replay recreates the same input manifest and decision identifiers.
- **ARCH-007 — Explicit uncertainty.** Unsupported instrument features, uncalibrated model output and unresolved state are represented as unavailable/unknown, never fabricated. *Acceptance:* unknowns fail validation and are visible in reports.
- **ARCH-008 — Modular monolith first.** Keep domain boundaries and transactions explicit; split deployment units only for a documented isolation/scaling/availability reason. *Acceptance:* every proposed service boundary has a decision record and measured reason.
- **ARCH-009 — Evidence before complexity.** Every new strategy, data feed or AI component requires an owner, cost budget, success metric, tests and retirement criterion. *Acceptance:* component cannot be promoted without a release/evaluation record.
- **ARCH-010 — Immutable audit history.** Correct an event by appending a correction/reversal, not silently mutating an executed trading fact. *Acceptance:* audit verification detects alteration or missing sequence/hash where implemented.

## 6. Assumptions and Constraints

- The initial user/product model, venue, instruments, accounting currency, strategy horizon, data provider, budget and risk appetite are not confirmed by the available documents.
- The v1/v2 documents and audit are source documents available in this workspace. They are not proof of current repository state.
- Venue capabilities differ. All live functionality MUST be gated by a tested adapter capability profile; unsupported order semantics MUST fail closed.
- The MVP should use a product type whose price, quantity, fee and inventory semantics are fully documented. A recommended candidate profile is a single venue and non-leveraged spot instruments, but the owner must approve or replace it.
- Every production value marked `PROPOSED` requires an explicit approval and versioned configuration before release.
- This specification does not substitute for market-data licensing, platform terms or jurisdiction-specific legal/compliance review.

## 7. Open Architectural Decisions (ADRs)

No implementation may convert these into invisible defaults. Each decision record must include the owner, deadline, selected option, rejected options, rationale, consequences and tests required.

| ADR | Question | Recommended option | Status | Owner / blocks |
|---|---|---|---|---|
| ADR-001 | Own-account tool or multi-tenant product? | Build first around a single controlled account; multi-tenant isolation is later scope | OPEN | Product owner; blocks account/security architecture finalization |
| ADR-002 | First venue, instrument class, account type and instruments? | One venue, one product type, small allowlist; candidate is non-leveraged spot | OPEN | Product + trading owner; blocks adapter/live design |
| ADR-003 | First strategy/horizon? | One simple deterministic baseline that can be specified and tested | OPEN | Quant owner; blocks strategy gate thresholds |
| ADR-004 | Leverage, shorting, derivatives allowed? | Disabled in MVP | PROPOSED | Risk owner; blocks any margin/derivative support |
| ADR-005 | Is AI allowed to affect eligibility/sizing? | Shadow-only initially; no effect on order eligibility or sizing | PROPOSED | Risk/product owner; blocks decision-path AI influence |
| ADR-006 | Data providers/licences/retention rights? | Only verified sources with documented PIT availability and use rights | OPEN | Data/legal owner; blocks use of affected data |
| ADR-007 | Account currency and accounting policy? | Explicit venue/product profile; no universal accounting default | OPEN | Accounting/risk owner; blocks PnL and Live |
| ADR-008 | Risk limits, drawdown thresholds and session reset? | Versioned approved risk policy; live disabled until numeric values are set | OPEN | Risk owner; blocks all Live |
| ADR-009 | Protective order and emergency workflow per venue? | Use native/bracket/OCO semantics only after adapter contract tests; otherwise approved fallback | OPEN | Execution + risk owner; blocks Live |
| ADR-010 | SLO, RPO/RTO, retention, alert delivery and budget? | Adopt initial proposed NFR profile in §42 or approve another | OPEN | SRE/product owner; blocks Production readiness |
| ADR-011 | AI providers/models and spend cap? | One measured optional provider, explicit model ID and hard budget | OPEN | AI/product owner; blocks production AI |
| ADR-012 | Legal/regulatory obligations and data terms? | Review before external customer access or Live beyond approved personal use | OPEN | Owner + qualified counsel; blocks affected product scope |
| ADR-013 | Risk aggregation and correlated stress model for MVP? | Hard concentration/absolute exposure limits first; validated factor/correlation stress later | PROPOSED | Risk/quant owner; blocks multi-asset scale |
| ADR-014 | Holdout custodian and experiment access controls? | Separate role/credentials, immutable manifest, no routine researcher access | PROPOSED | Quant/research owner; blocks final validation |

## 8. System Overview

The system is divided into logical domains with explicit authority:

1. Market Connectivity and Reference Data.
2. Canonical Data Store and Point-in-Time Service.
3. Feature Engine.
4. Optional Market Intelligence modules.
5. Strategy Engine.
6. Decision Coordinator.
7. Portfolio Ledger and Risk Engine.
8. Order Intent / Execution Engine.
9. Venue Adapter and Reconciliation.
10. Backtest, Replay, Shadow and Paper Simulation.
11. Audit, Observability and Control Plane.
12. External API/UI.

The market analysis path may be asynchronous. The critical pre-trade path must be serialized at the account/portfolio risk boundary: a candidate is evaluated against one current portfolio version, resources are atomically reserved, then a durable order intent is written. Execution can call the venue only after commit. If the portfolio version changes before the final gate, the order must be revalidated or rejected.

## 9. Context Diagram

```text
  Market venues / data providers / news providers
                      |
                      v
  [Connectivity + Reference Data]
                      |
                      v
  [Canonical/PIT Data] ---> [Feature Engine] ---> [Optional Intelligence]
                                                  (LLM has no venue keys)
                      
  [Feature + Evidence] ---> [Strategy Engine]
                                    |
                                    v
                           [Decision Coordinator]
                                    |
                                    v
                      [Portfolio Ledger + Risk Engine]
                                    |
                        atomic reservation + verdict
                                    v
                     [Durable Order Intent / Outbox]
                                    |
                                    v
                    [Execution Engine + Venue Adapter]
                                    |
                                    v
                             Venue / Broker
                                    |
                          orders, fills, balances
                                    v
                         [Reconciliation Service]
                                    |
                                    v
                    [Position / Account / PnL Ledger]
                                    |
                                    v
                  [Audit / Metrics / Alerts / Reporting]

  Research datasets ---> [Backtest / Replay / Statistics]
  Live market stream ---> [Shadow / Paper Simulator]
  [Control Plane] governs mode, releases, keys, limits and approvals.
```

## 10. Container Architecture

**Initial deployment recommendation (`PROPOSED`):** one application repository and modular codebase, one transactional relational database, a market-data ingestion process, an isolated execution worker, and a separate research/backtest runner. Add a queue only if measured workloads require it. Use object storage for immutable historical datasets/reports if needed. Redis or a streaming platform is optional and must not become the authoritative ledger for orders or reservations.

| Container / module | Owns | Must not own | Consistency expectation |
|---|---|---|---|
| Market ingest | Provider connections, raw event capture, source sequence/cursor | Risk verdicts or order submission | At-least-once delivery accepted; deduplication by source/event key |
| Canonical data/PIT | Normalized records, availability times, dataset manifests | Exchange account truth | Append raw events; version corrections |
| Feature/analysis | Feature values and optional analysis evidence | Capital reservations or trading credentials | Reproducible result by input/version |
| Strategy/decision | Candidate signals, deterministic eligibility and policy evaluation | Venue secrets or bypass of Risk Engine | Decisions tie to portfolio snapshot/version |
| Portfolio/risk ledger | Balance/position projections, exposure, risk policy and reservations | Venue API calls | Transactional serialization for risk admission |
| Execution worker | Outbox consumption, venue API, order status and fills | Strategy logic, unreviewed sizing | Durable at-least-once internal processing; external side effects reconciled |
| Backtest/research | Historical event simulation, metrics and experiment registry | Live credentials | Reproducible isolated workload |
| Control plane | Deployment mode, release manifest, operator approvals, config version | Silent mutation of prior audit facts | RBAC and append-only approvals |
| Observability | Logs, metrics, traces, alerts and runbooks | Financial source of truth | Eventual consistency acceptable for dashboards, not pre-trade checks |

### 10.1. Consistency boundaries

- Risk reservation and order intent creation MUST be committed atomically in one authoritative transaction, or through an equivalently proven reservation protocol.
- A venue API request cannot be part of the database transaction. Persist intent and unique identifiers first, call the venue second, then reconcile the resulting external state.
- Fill events are append-only facts; account/position states are projections that can be rebuilt from the event ledger plus venue reconciliation.
- Metrics, analytics and reports may be asynchronous and eventually consistent. Risk admission, quantity validation and order lifecycle cannot depend on stale dashboard projections.

## 11. Component Contracts and Ownership

- **Reference Data:** authoritative contract/instrument metadata, precision, session calendar, fees and capability profile.
- **Data Quality:** status and freshness decisions for each data class/instrument; fail-closed policy for trading-required inputs.
- **Feature Engine:** pure calculations over versioned input windows.
- **Intelligence:** source-backed observations/scenarios and explicit uncertainty; no trading authority.
- **Strategy Engine:** deterministic mapping of valid features/state to zero or more candidates.
- **Decision Coordinator:** validates age, deduplication, strategy lifecycle, account snapshot, costs, risk and reservation sequencing.
- **Risk Engine:** returns Allow/Deny/Reduce plus measurements, limits, policy version and reservation requirements. It does not call the exchange.
- **Execution Engine:** validates order format, persists state transitions, submits/reconciles external orders and records fills.
- **Portfolio/Accounting:** derives balances/positions/PNL from product-specific events; compares projections with venue observations.
- **Control Plane:** separate approval path for Live and risk configuration changes.

No component may rely on a text field to make a critical financial decision when a typed field and deterministic formula are required.

## 12. Core Data and Decision Flows

### 12.1. New signal flow

1. Ingest raw event and persist source metadata.
2. Normalize and validate; mark invalid/stale/degraded records explicitly.
3. Produce a canonical version and availability timestamp.
4. Calculate features with immutable formula versions.
5. Produce optional analysis evidence; invalid, stale or unavailable AI output is non-blocking unless a separately approved policy requires it (MVP does not).
6. Strategy evaluates its versioned rules and emits zero or more candidates.
7. Candidate validator checks schema, expiry, input manifest, duplicate key, and allowed strategy/instrument/mode.
8. Decision Coordinator reads one portfolio/account state version and estimates execution costs.
9. Risk Engine calculates full post-trade risk and requests an atomic reservation. If version/limits changed, reevaluate.
10. Persist Risk Verdict, reservation, and Order Intent together.
11. Execution worker submits only committed intents; transitions state before/after external call and reconciles uncertain results.
12. Venue events/fills update the event ledger; protective coverage and account/position projections are recomputed.
13. Audit and monitoring record the full causal chain.

### 12.2. Parallel vs sequential work

Data ingestion, unrelated feature calculations and optional analysis can run in parallel. Strategy candidates for the same account may be generated in parallel but **risk admission must be serialized or atomically compare-and-reserve**. Cost estimation may be precomputed, but must be validated against current market state before reserve/submit. Execution of distinct already-reserved intents may run concurrently only if the shared risk and venue rate-limit contracts make this safe. A strategy may not act on a stale shared-capital snapshot.

## 13. Market Data Model

- **DATA-001:** Every raw event MUST preserve source/provider, venue, instrument identifier, source sequence or event ID if available, `event_time`, `published_at` if applicable, `received_at`, `processed_at`, source timezone/clock metadata and raw/canonical schema version. *Acceptance:* ingestion fixtures retain all timestamps and source IDs.
- **DATA-002:** Timestamps used for computation MUST be normalized to UTC internally, while preserving original source value/timezone for audit. Session calendars remain exchange-specific. *Acceptance:* daylight-saving/session fixtures do not shift events into the wrong trading session.
- **DATA-003:** Instrument identity MUST be internal and stable, with venue symbol mapping, base/quote or settlement currencies, product type, tick/lot size, multiplier, contract expiry, trading session and effective validity period. *Acceptance:* a symbol change/new contract does not rewrite historical identity.
- **DATA-004:** Instrument specification changes MUST be versioned with `valid_from` and `known_at`. Backtests use the version available at the simulated time. *Acceptance:* historical fee/tick/contract spec changes reproduce prior calculations.
- **DATA-005:** Raw and canonical layers MUST be distinct. Corrections to canonical data cannot silently destroy raw evidence. *Acceptance:* corrected event retains original payload/checksum and correction reason.
- **DATA-006:** Each dataset run MUST have a manifest containing source versions, queried interval, ingestion cutoff, schema version, gaps, correction policy, licensing/retention reference and content hash or equivalent stable identity. *Acceptance:* backtest report resolves to immutable manifest.
- **DATA-007:** Point-in-time reads MUST filter on when information became available, not only the final event date. Fundamental revisions and economic release revisions must retain vintage where the source provides it. *Acceptance:* test with a later revision proves the earlier strategy run sees only the earlier vintage.
- **DATA-008:** Late or out-of-order events MUST be handled by a documented policy: buffer within a bounded lateness window where the strategy permits, then issue a correction/versioned recomputation; past live decisions are not rewritten. *Acceptance:* delayed event test preserves the original decision and marks later correction separately.
- **DATA-009:** Duplicate source events MUST be idempotently ingested using source/event key where possible and content/time fallback where necessary. *Acceptance:* redelivery creates no duplicate feature or fill event.
- **DATA-010:** Missing data MUST remain missing/invalid unless a documented, versioned fill method is justified for that feature and is available at the simulated time. *Acceptance:* no forward-fill from a future observation; feature returns unavailable with insufficient history.
- **DATA-011:** Each data class MUST define a freshness policy and an explicit unit (ms, seconds, bars, or sessions). Staleness threshold is instrument/strategy/provider configuration, not an undocumented global constant. *Acceptance:* an event beyond approved age blocks the dependent candidate.
- **DATA-012:** Each provider adapter MUST expose expected heartbeat/rate limits, reconnect and historical-repair mechanisms, supported fields, timestamp semantics and degradation states. *Acceptance:* outage/reconnect tests repair gaps or raise a blocking quality state.
- **DATA-013:** Exchange calendars, holidays, session breaks, auctions, expiries, corporate actions and timezone changes MUST be modeled for the selected product. *Acceptance:* market-close/holiday/boundary fixtures have correct tradability status.
- **DATA-014:** All derived records MUST include input IDs/hashes, formula version, `as_of`, `available_at`, quality status and computation version. *Acceptance:* recomputation can identify exactly which inputs produced each feature.
- **DATA-015:** The system MUST validate market price, volume, spread and order-book values against instrument-specific invariants; violations are quarantined, not blindly clamped. *Acceptance:* zero/negative/outlier fixtures follow the documented instrument rules.
- **DATA-016:** Multi-provider data may be cross-checked only under an explicit source-precedence and clock-alignment policy. Disagreement beyond tolerance produces `CONFLICTED`, not an arbitrary average. *Acceptance:* conflicting provider fixture blocks risk-increasing actions where the affected field is required.
- **DATA-017:** Market-data licensing and permitted usage/retention MUST be recorded per source before production consumption. *Acceptance:* source cannot be marked production-approved without licence/terms owner and retention metadata.
- **DATA-018:** If a dataset correction affects features after a live decision, the historical audit must preserve the version originally available and separately link the corrected replay. *Acceptance:* audit replay distinguishes as-traded and corrected-data results.

## 14. Data Quality and Freshness

Data quality is a typed state, not a log message. Minimum states: `VALID`, `DEGRADED`, `STALE`, `MISSING`, `CONFLICTED`, `UNSUPPORTED`, `RECOVERING`. Each strategy declares which inputs are mandatory and its maximum age, gap allowance and confidence bounds. There is no generic rule that all markets are fresh for the same number of seconds.

- **DATA-019:** The trading-required data set MUST be checked immediately before risk reservation and again before submit if the configured freshness window may have elapsed. *Acceptance:* delayed execution crossing expiry cancels/revalidates intent before new risk.
- **DATA-020:** During provider outage, the system MUST distinguish a recovered connection from a fully repaired data stream. It remains degraded until gap detection and backfill policy pass. *Acceptance:* reconnect alone does not set `VALID` while a required gap remains.
- **DATA-021:** The source precedence, fallback provider, tolerated spread/price divergence and fallback age MUST be approved per market/product. If no valid source remains, the strategy returns `NO_TRADE`. *Acceptance:* failure of primary and stale secondary stops new entries.
- **DATA-022:** `NO_TRADE` reasons caused by data quality MUST be queryable by instrument and time, not folded into generic errors. *Acceptance:* operations report lists counts/duration by reason.

## 15. Market Intelligence Modules

Intelligence modules are optional and must not be created as separate “agents” merely to imitate an analyst team. Use deterministic algorithms for numerical facts; use LLM only where unstructured text interpretation adds demonstrable value.

| Module | Required inputs and checks | Allowed output | Quality measure and test | Trading influence in MVP |
|---|---|---|---|---|
| Technical Analysis | PIT bars, session context, deterministic features and quality state | Observed trend/levels/conditions derived from input IDs | Reference-indicator tests; stability and missing-data tests | Features may feed deterministic baseline strategy; no free-form LLM output as a numeric fact |
| Quantitative Analysis | Versioned event/price sets, hypothesis registry, cost model | Test results, distributions, uncertainty and diagnostics | Reproducible experiment and statistical review | Research only |
| Market Regime | Valid feature windows, model/version and horizon | `trend/range/volatile/stress/unknown` plus score and validity horizon | Out-of-sample regime classification, drift and false-change analysis | Optional filter only after pre-registered test; disabled by default in MVP |
| News Intelligence | Licensed sources, publication/availability times, dedup keys, claim/source links | Structured event, exact claims, relevance, uncertainty and possible scenarios | Source extraction precision/recall, latency, false-event rate and human audit sample | Shadow/advisory only initially |
| Fundamental Analysis | PIT financial/economic releases, revision vintages, known calendars | Structured factors, latest known value and data age | Vintage correctness, missingness, source reconciliation | Research/advisory only initially |
| Cross-Market Analysis | Synchronized PIT price/factor series and currency exposure | Measured relation, window, uncertainty and stability summary | Walk-forward stability; regime sensitivity; no causal claim from correlation alone | Research only until approved risk methodology exists |
| Portfolio Intelligence | Current portfolio ledger and tested scenario definitions | Exposure/concentration/stress reports | Reconcile report to ledger and scenario tests | Reports; never owns Risk Engine verdict |
| AI-assisted Research | Experiment registry, allowed datasets, compute budget | Candidate hypotheses tagged unverified | Reproducibility, experiments-per-edge, independent validation and cost | Offline only; no automatic promotion |

- **INTEL-001:** Every analytical module MUST expose a versioned typed contract: input IDs, `as_of`, `available_at`, status, observations, hypotheses, uncertainty, expiry, computation/model metadata and errors. *Acceptance:* contract tests reject missing schema fields and unknown status values.
- **INTEL-002:** An analytic output MUST separate observed facts from inferred claims and hypotheses. *Acceptance:* test schema requires a claim type and source/feature references for material claims.
- **INTEL-003:** Missing or low-quality data MUST yield `insufficient_data`, `stale`, `conflicted` or `error`; it MUST NOT be represented as a confident scenario. *Acceptance:* corresponding fixtures produce invalid output rather than a directional recommendation.
- **INTEL-004:** Source duplication and syndicated news MUST not count as independent confirmations. *Acceptance:* near-duplicate event fixture maps to one event cluster with explicit source links.
- **INTEL-005:** Correlation MUST NOT be described as causation without a separate causal identification design. *Acceptance:* reporting templates label correlation and window explicitly.
- **INTEL-006:** A module is retained only when it has an owner, cost/latency budget, evaluation dataset, quality metrics and retirement criteria. *Acceptance:* release review rejects modules without this record.
- **INTEL-007:** Regime labels MUST include horizon, features/model version and `unknown` state; no strategy assumes a regime is certain. *Acceptance:* missing/shifted features yield `unknown` and defined strategy behavior.
- **INTEL-008:** LLM-produced outputs MUST never be used as the canonical source of numerical market values, account values or risk limits. *Acceptance:* architecture/dependency test proves these values are sourced from deterministic calculation services.

## 16. Strategy Engine

A strategy is a versioned deterministic function from valid point-in-time inputs and declared prior state to zero or more candidate actions. Strategy state is durable and versioned. Rule changes create a new strategy version rather than mutating a version used by an active run.

- **STRAT-001:** Each strategy MUST declare `strategy_id`, immutable version, owner, instruments/product types, time horizon, required data/features, entry/exit conditions, invalidation conditions, repeat-entry policy, position policy, supported modes, parameters and unsupported conditions. *Acceptance:* registry rejects a strategy missing a required field.
- **STRAT-002:** Entry/exit rules and parameters MUST be machine-evaluable and have a deterministic replay contract. *Acceptance:* known event stream produces expected candidates and strategy state transitions.
- **STRAT-003:** A candidate MUST carry `signal_id`, idempotency key, strategy version, instrument/account/venue profile, action, data manifest, `as_of`, creation/expiry timestamps, reason codes, invalidation rule, cost estimate reference and position-cycle reference. *Acceptance:* schema and expiry tests reject incomplete/stale candidates.
- **STRAT-004:** Strategy MUST define repeat behavior per bar/event/position, including cooldown and permitted re-entry. Deduplication of analytical work is separate from an intentional additional position order. *Acceptance:* replay creates one candidate for a duplicate event unless explicit strategy policy permits another action with a distinct idempotency key.
- **STRAT-005:** Multiple candidates MUST not independently spend capital. Candidate ranking/allocation is performed centrally under a documented deterministic policy. *Acceptance:* concurrent signals produce a repeatable allowed/rejected/downsized allocation under a fixed account state.
- **STRAT-006:** Strategy parameter changes require new version, diff, review, tests and revalidation gates. *Acceptance:* active/approved version cannot be silently mutated.
- **STRAT-007:** Strategies MUST declare the behavior when any required data, feature or portfolio input is unavailable. Default is no new risk. *Acceptance:* missing required input yields `NO_TRADE` with reason.
- **STRAT-008:** Conflicting signals are resolved by an explicit policy (priority, mutual exclusion, netting/allocator or reject). No hidden “last writer wins”. *Acceptance:* conflict fixtures have deterministic outcomes.
- **STRAT-009:** Strategy lifecycle MUST be separate from system deployment and order lifecycle. Suggested values: `DRAFT`, `RESEARCH`, `VALIDATION`, `PAPER_APPROVED`, `LIVE_APPROVED`, `SUSPENDED`, `RETIRED`. *Acceptance:* strategy status cannot activate global Live mode.
- **STRAT-010:** The first proof strategy MUST be independent of LLM output. *Acceptance:* all baseline decisions can be replayed with AI disabled.
- **STRAT-011:** Strategy acceptance criteria are fixed before accessing final holdout results. *Acceptance:* experiment metadata timestamp predates the holdout run and is immutable.
- **STRAT-012:** Each strategy MUST declare its expected position/exit semantics and whether protection is mandatory. Strategies that increase risk without defined exit/risk model are ineligible for Live. *Acceptance:* risk gate rejects incomplete exit contract.

## 17. Decision Engine and Capital Allocation

Decision sequence is normative:

1. Validate candidate schema and provenance.
2. Validate strategy lifecycle, mode permission, instrument/product capability and candidate expiry.
3. Validate data freshness and required features.
4. Resolve duplicate/conflicting candidates under the allocator policy.
5. Read current account, position, open order, market and portfolio versions.
6. Estimate spread, fees, slippage/impact, financing and execution feasibility.
7. Calculate proposed post-trade exposure and stressed loss using Risk Engine.
8. Apply all policy limits and account safety conditions.
9. Atomically reserve capital/risk against a current portfolio version.
10. Persist decision, verdict, reservation and Order Intent in one durable transaction/outbox pattern.
11. Dispatch only committed intent; immediately revalidate if data or state expires before submit.

- **FR-001:** No Order Intent that increases risk may be created without a fresh, approving Risk Verdict and a successful reservation. *Acceptance:* bypass attempts fail in integration tests.
- **FR-002:** The allocator MUST consider all strategies and outstanding reservations for the account, not only filled positions. *Acceptance:* reserved but unfilled orders reduce capacity available to new candidates.
- **FR-003:** The allocator MUST use a deterministic tie-break policy for simultaneous valid signals, such as approved priority followed by stable signal ID; arbitrary DB/query order is forbidden. *Acceptance:* repeated runs with identical events produce identical allocation order.
- **FR-004:** If portfolio version changes during evaluation or any limit is consumed by another reservation, risk must be recomputed atomically or the candidate rejected. *Acceptance:* concurrency stress test never oversubscribes caps.
- **FR-005:** A reservation MUST include account, strategy, instrument, intended order size, worst-case risk measure, capital/margin amount, policy version, expiry/renewal semantics and linked intent ID. *Acceptance:* ledger can explain reservation amount and lifecycle.
- **FR-006:** Pending/unknown orders hold a conservative reservation for the possible remaining exposure until resolved. *Acceptance:* submit timeout does not release reserved risk.
- **FR-007:** Risk reduction may be allowed under `NO_NEW_RISK`, but only if direction/quantity are justified by reconciled state and product rules. *Acceptance:* no close order is generated from an unknown position snapshot.
- **FR-008:** Cost estimate must include all applicable known costs and record uncertainty/upper-bound assumptions. If cost model or liquidity data is not available for the required strategy horizon, candidate is rejected. *Acceptance:* missing fee/slippage profile blocks the relevant trade.
- **FR-009:** Decision records MUST preserve all rule outcomes, not just a final boolean, including limit measurement, threshold, policy/config version and reason codes. *Acceptance:* auditor reconstructs allow/deny from record and policy version.
- **FR-010:** A decision expires when its input data, price limit, account snapshot or candidate validity exceeds approved bounds. *Acceptance:* delayed intent triggers revalidation, not blind submit.

## 18. Risk Model

Risk Engine is an independent deterministic domain. It must be able to deny a trade regardless of AI sentiment, signal strength, historical PnL or operator convenience. Numeric appetite values are configuration governed by an owner; formulas and fail-closed behavior are normative.

### 18.1. Common units and definitions

All risk amounts are measured in the account's approved base currency, using an explicit, timestamped FX conversion source. The engine distinguishes:

- `equity`: account value at valuation marks, after relevant known liabilities;
- `cash_available`: funds available for new orders under venue-specific rules;
- `capital_reserved`: capital tied to open orders/reservations;
- `gross_exposure`: sum of absolute market values across included positions;
- `net_exposure`: signed sum only where the product's exposure semantics support it;
- `position_stress_loss`: modeled loss under approved exit/gap/cost scenarios, not a guaranteed maximum loss;
- `portfolio_stress_loss`: aggregate modeled loss under coherent scenarios, avoiding double-counting where model design specifies it;
- `realized_pnl`, `unrealized_pnl`, `fees`, `funding`, `borrow_costs`: separately recorded accounting measures.

Conversion rates MUST use point-in-time marks appropriate to the decision. If currency conversion is unavailable/stale, actions requiring it are denied. Account equity is not interchangeable with available cash or buying power.

### 18.2. Position sizing formula family

For supported linear products, let:

- `E` = current account equity in base currency;
- `r_trade` = owner-approved maximum planned risk fraction for this action;
- `R_budget = E × r_trade`;
- `q` = absolute proposed quantity after lot rounding;
- `m` = product multiplier in quote currency per price unit per quantity unit;
- `P_entry` = conservative executable entry price, not simply last traded price;
- `P_exit` = planned stop/exit stress price;
- `FX_qb` = point-in-time conversion from quote currency to base currency;
- `C(q)` = fees + expected slippage/impact + financing/carry applicable to the modeled holding horizon;
- `G(q)` = additional gap/adverse execution buffer under the approved scenario profile.

For a linear contract where a price-difference model is valid:

`R_stress(q) = q × m × abs(P_entry − P_exit) × FX_qb + C(q) + G(q)`.

Initial size is the greatest permitted lot-rounded quantity satisfying **all** constraints, including `R_stress(q) ≤ R_budget`, instrument/account/strategy gross exposure, cash/margin, concentration, liquidity/participation and venue minimum/maximum quantity. If rounding down causes quantity below venue minimum, do not round up to the minimum; reject the order. This equation is **not** a universal model for options or other nonlinear products; such products are unsupported until an instrument-specific valuation/stress model is approved and tested.

If the proposed action has no defensible exit/stress price, unbounded/undefined loss, missing multiplier, unknown conversion, unavailable relevant cost, or a limit without an approved value, Risk Engine returns Deny for new risk. Stop loss is a scenario input, not a loss guarantee.

- **RISK-001:** Sizing MUST compute the max allowed quantity as the minimum of every applicable constraint and round down to the instrument quantity step. *Acceptance:* fixture proves no constraint is exceeded after rounding; below-minimum result is rejected.
- **RISK-002:** Risk policy MUST specify currency, valuation mark, reset timezone/calendar, equity source, stale-age bound and missing-input behavior. *Acceptance:* invalid/incomplete policy fails startup/Live readiness.
- **RISK-003:** Every risk result MUST store formula/policy version, input values, units, FX mark/time, proposed size, post-trade measures and reason codes. *Acceptance:* deterministic recomputation matches recorded result within documented numerical precision.
- **RISK-004:** Every risk-increasing action MUST pass trade, strategy, instrument, venue, account and aggregate portfolio limits. *Acceptance:* each cap has an exceedance test.
- **RISK-005:** Risk limits MUST be approved numeric configuration; no placeholder/default permits Live. *Acceptance:* Live activation fails if a required limit has no signed approved value.

### 18.3. Risk types and algorithms

| Risk control | Required computation / data | Failure behavior | Minimum test |
|---|---|---|---|
| Planned per-trade risk | Formula in §18.2 with exit/stress price, costs, multiplier and FX conversion | Deny if any term unavailable or `R_stress` exceeds budget | Quantity/risk boundary and rounding properties |
| Position risk | Recompute whole position exposure and stressed exit loss after every fill/add/reduction, including fees and remaining protective quantity | Deny additions if post-action portfolio/position risk violates policy | Partial-fill and exit-price shock cases |
| Aggregate gross exposure | Sum absolute market value per approved price/currency conversion, including open-order reservations | Deny new risk over cap | Simultaneous candidates, multiple instruments |
| Net exposure | Signed exposure where instrument economics permit; report gross and net separately | Do not use netting to hide gross or basis risk | Long/short offset scenarios; derivatives require own model |
| Concentration | Cap per instrument, issuer, underlying, sector, currency, strategy and venue as configured | Deny/resize if cap would be exceeded | Many correlated instruments in same group |
| Correlation/factor stress | Only use validated, PIT covariance/factor model; calculate `ΔPnL ≈ exposures × shocks` for documented scenarios; report estimation window and uncertainty | If model stale, revert to stricter hard exposure/concentration caps; do not pretend correlation protection exists | Regime shift and correlation-to-one stress |
| Gap risk | Scenario move from observed mark to adverse exit mark, plus slippage/market impact and fees | Deny if no approved stress scenario for product/profile | Gap-through-stop scenario |
| Liquidity/market impact | Spread, depth/volume, participation cap and impact estimate at proposed size | Deny above max spread/impact or when required depth unavailable | Thin book/empty book/stale quote |
| Leverage/margin | Venue-specific initial/maintenance margin and buying power; include open orders and fees where applicable | MVP: reject leveraged products; otherwise deny on missing margin model or inadequate cushion | Margin threshold and simulated margin increase |
| Liquidation risk | Venue-specific liquidation/maintenance logic and adverse-price scenarios | Unsupported until model is implemented; deny Live for affected product | Price shock/funding/margin event |
| Daily loss | Realized plus defined mark-to-market component, fees and funding, from approved session reset to current time | Trigger `NO_NEW_RISK` or approved account lock at threshold | Reset boundary, timezone and late fill |
| Drawdown | `(peak_equity − current_equity) / peak_equity` under approved valuation/reset policy; persistence and recovery criteria explicit | On breach, lock increases; re-entry requires owner-approved recovery process | Restart must not reset peak; stale mark handling |
| Data/infrastructure risk | Freshness, reconciliation, venue health, clock skew, risk-engine health, audit write availability | Deny increases on critical dependency failure | Each dependency forced unhealthy |
| Operational loss budget | Rejections, repeated submit unknowns, unexplained state differences, execution errors | Trip configurable circuit breaker; notify operator | Fault-rate burst and reset approval |

- **RISK-006:** Reservation of risk/capital MUST be atomic across all strategies for an account. *Acceptance:* parallel test with N candidates never exceeds account/strategy/instrument limits.
- **RISK-007:** A reserved amount MUST be transferred from pending-order reservation to actual exposure as fills occur, without a gap in total risk accounting. *Acceptance:* interleaved fills/cancel tests show no temporarily unreserved possible exposure.
- **RISK-008:** Risk admission MUST include open orders that could fill and outstanding unknown submits. *Acceptance:* pending order blocks a conflicting second order.
- **RISK-009:** All limits MUST define breach semantics: deny/resize, no-new-risk, reduce-only, account lock or emergency workflow. *Acceptance:* each configuration field has an explicit state transition test.
- **RISK-010:** Daily loss reset and drawdown peak MUST be persisted using approved market/account calendar, not process start time. *Acceptance:* restart at reset boundary does not erase loss or peak state.
- **RISK-011:** `NO_NEW_RISK` is sticky until explicit recovery conditions are met and logged. A provider reconnect alone is not enough if reconciliation is outstanding. *Acceptance:* system cannot self-unlock when a critical mismatch remains.
- **RISK-012:** Kill switch MUST prevent new risk through every entry point, including scheduled jobs/retries/manual APIs. *Acceptance:* all order-creation paths are disabled under emergency state.
- **RISK-013:** Emergency closing/reducing orders MUST use current reconciled positions and reduce-only semantics when supported; no blind market “close all” request on unknown exposure. *Acceptance:* unknown position causes reconciliation, not arbitrary opposite order.
- **RISK-014:** Any future position addition (averaging, DCA, pyramiding or scale-in) MUST re-run full post-action position and portfolio risk; lowering average entry is not a risk benefit by itself. *Acceptance:* addition rejected when total stress loss/concentration cap is breached.
- **RISK-015:** Risk Engine unavailability or invalid output MUST deny new risk. No strategy may substitute a local heuristic for central approval. *Acceptance:* dependency timeout returns deny/no-new-risk.
- **RISK-016:** Risk output can allow a smaller quantity only by returning the exact adjusted size and recomputed reservation; caller cannot edit size post-verdict. *Acceptance:* tampered order quantity invalidates the verdict.
- **RISK-017:** Config updates to risk limits require a designated risk owner, approval trail, schema/range validation and version activation. Loosening a limit requires explicit separate approval. *Acceptance:* unapproved live config change is rejected and audited.
- **RISK-018:** Risk reports MUST distinguish modelled stress loss from hard maximum loss; no report may describe stops or estimates as a guaranteed bound. *Acceptance:* report and UI terminology tests.
- **RISK-019:** Correlation/portfolio stress data must be PIT, quality-checked and versioned; where unsupported, use conservative hard concentration caps rather than a fictional covariance precision. *Acceptance:* unavailable/unstable model switches to documented conservative policy or blocks the affected action.

## 19. Portfolio Model

The Portfolio Ledger is the single admission view for the account. It combines known venue balances, positions, pending orders, reservations, realized cash flows, fees and risk aggregates. It must distinguish actual venue state, internal accounting state and computed decision snapshots.

- **PORT-001:** Portfolio state MUST have a monotonic version and an `as_of`/reconciliation status. *Acceptance:* each Decision references a specific version and rejects stale/mismatched snapshots.
- **PORT-002:** Portfolio exposure MUST include open positions plus potential fills from acknowledged, partially filled, cancel-pending and unknown orders, without double counting known filled quantity. *Acceptance:* order/fill interleaving invariants pass.
- **PORT-003:** Available capacity MUST reflect cash/margin rules, existing orders, reservations, fees and applicable product restrictions. *Acceptance:* venue-specific fixtures match the approved profile.
- **PORT-004:** Portfolio aggregation MUST retain gross exposure, net exposure where meaningful, currency exposures, strategy allocation and concentration groups separately. *Acceptance:* portfolio view explains a cap breach by instrument/group.
- **PORT-005:** If local position or balance differs from venue reconciliation beyond approved tolerance, new risk is blocked until the difference is resolved or explicitly accepted under a documented adjustment workflow. *Acceptance:* mismatch test blocks order admission.
- **PORT-006:** Any manual adjustment to inventory/cash MUST create a signed/audited adjustment event with actor, source and reason; it cannot mutate prior fills. *Acceptance:* reconciliation report contains adjustment history.
- **PORT-007:** Multi-account support, cross-account netting or client-level isolation is not enabled without a separate approved account model. *Acceptance:* configuration rejects unsupported multi-account modes.

## 20. Account, Position and PnL Model

A single generic inventory/PnL formula is unsafe across spot, margin, futures, perpetuals, FX and options. The system uses a shared event vocabulary plus a product-specific accounting profile and venue adapter. The first live profile may only include products whose accounting rules are implemented and independently tested.

### 20.1. Canonical ledger events

Minimum events: `BalanceSnapshot`, `OrderIntentCreated`, `OrderAccepted`, `OrderRejected`, `OrderCanceled`, `FillRecorded`, `FeeCharged`, `FundingCharged`, `BorrowAccrued`, `CashMovementObserved`, `CorporateActionObserved`, `PositionAdjustment`, `MarkPriceObserved`, `ReconciliationDifference`, `ReconciliationResolved`. Every event has stable ID, external ID where available, source, event/received time, idempotency key and immutable payload reference.

### 20.2. Core values

- `equity`: venue/account-specific valuation of assets and liabilities at specified marks; formula is defined by accounting profile.
- `available_balance`: venue-reported available funds or a proven reconstruction matching the venue rules; not assumed equal to cash less order value in every product.
- `reserved_capital`: the platform's admission reservation for pending intents; distinguish it from margin reserved by venue.
- `realized_pnl`: product-specific recognized PnL from closed/reduced exposure under chosen accounting policy, plus separately reported costs where needed.
- `unrealized_pnl`: valuation of open exposure using declared mark source/time, with stale/estimated marks flagged.
- `average_entry_price`: a descriptive position statistic derived under the product's inventory/accounting rules; not a universal realized-PnL method.
- `net_pnl`: clearly defined report measure after commissions, funding, borrow, roll, FX conversion and other applicable costs for the selected period.

- **ACCT-001:** Every supported product MUST have an `AccountingProfile` specifying position units, contract multiplier, quote/settlement currency, price/mark source, realized PnL policy, fee/funding/borrow events, rounding and reconciliation fields. *Acceptance:* product cannot be marked Live-capable without an approved profile and fixtures.
- **ACCT-002:** Spot inventory MUST account for asset and quote-currency cash flows plus fees in the asset/fee currency. *Acceptance:* buy/sell/fee fixtures reconcile to balance and remaining inventory.
- **ACCT-003:** Margin/futures/perpetual profiles MUST include venue-specific margin, settlement, multiplier, funding/borrow/roll and liquidation semantics; unsupported models are disabled. *Acceptance:* product contract tests match venue definitions.
- **ACCT-004:** Every fill MUST be recorded exactly once by venue fill ID or robust adapter idempotency scheme. *Acceptance:* duplicated fill webhook does not duplicate quantity or fee.
- **ACCT-005:** Partial fills MUST update filled quantity, remaining order quantity, fees and position exposure incrementally. *Acceptance:* partial-fill/cancel scenario reconciles.
- **ACCT-006:** Fees charged in a different asset MUST be represented as a separate cash/inventory event and converted for reporting using documented marks. *Acceptance:* fee-in-base/quote/third-asset fixtures balance.
- **ACCT-007:** FX conversions MUST record source, timestamp, rate and base currency; stale/unavailable conversion is flagged and cannot silently become zero. *Acceptance:* report distinguishes mark-to-market estimate from authoritative venue value.
- **ACCT-008:** Quantity and money precision MUST use decimal/fixed-point arithmetic where financial precision requires it; binary floating point must not be the authoritative monetary ledger. *Acceptance:* boundary/rounding tests pass for tick, lot, fee and currency precision.
- **ACCT-009:** Venue-reported balances/positions and internal projections MUST be reconciled after startup/reconnect and periodically. *Acceptance:* fixtures for missing fill/duplicate fill/manual position adjustment identify and resolve discrepancies through audit events.
- **ACCT-010:** Restart recovery MUST rebuild projections from committed ledger and re-fetch authoritative venue state before allowing increased risk. *Acceptance:* kill-and-restart integration test reaches the same ledger state or remains locked.
- **ACCT-011:** Equity marks MUST identify whether they are venue-reported, calculated or stale-estimated. Risk policies specify which source is allowed for sizing. *Acceptance:* stale estimated mark cannot be used in Live sizing unless explicitly approved.
- **ACCT-012:** Corporate actions, expiries, contract rolls and settlement events MUST be represented explicitly where the supported asset type requires them. *Acceptance:* events do not silently alter quantities or average prices.

## 21. Position Management

Position management is a policy layer driven by fills and approved strategy rules. It does not treat intended orders as executed inventory. Every position-changing action re-evaluates actual filled quantity, pending orders, portfolio exposure and current protection coverage.

### 21.1. Initial entry

- **POS-001:** Initial quantity MUST come from Risk Engine and be rounded down to venue precision; strategy/AI cannot override it. *Acceptance:* a modified quantity no longer matches the verdict and is rejected.
- **POS-002:** For every entry, the position policy MUST identify the expected exit/invalidation rule, maximum holding horizon where applicable, allowed position additions, protection method and emergency action. *Acceptance:* incomplete policy cannot be Live-approved.
- **POS-003:** Actual average entry and position size MUST be derived from recorded fills and the selected accounting profile, not the submitted limit/market price. *Acceptance:* partial and multiple fill fixtures calculate the correct inventory basis.
- **POS-004:** Each fill MUST trigger recomputation of remaining exposure, costs, reservation, protective coverage and risk limits. *Acceptance:* partial entry that exceeds a limit is handled by the approved cancel/reduce/lock policy.
- **POS-005:** Protective orders MUST only be considered active when the venue acknowledgment and remaining protected quantity/semantics are verified. *Acceptance:* an unacknowledged stop does not mark the position protected.

### 21.2. Protective exits and stop types

A stop is a trigger condition. It is not a guarantee of execution at the trigger price.

- **Stop-market:** after trigger, sends a marketable order according to venue semantics. It usually prioritizes execution, but may fill significantly worse because of gaps, thin liquidity or volatility.
- **Stop-limit:** after trigger, creates a limit order. It controls the worst acceptable limit price but may not fill, leaving residual exposure open.
- **Native bracket/OCO:** semantics, mutual cancellation, partial-fill behavior, and replacement rules vary by venue and must be proven by adapter tests.
- **Client-side synthetic stop:** depends on connectivity, local process uptime, timely trigger feed and external submit. It has additional failure modes and must not be called equivalent to an exchange-native protective order.

- **POS-006:** The strategy must declare stop trigger source (last/mark/index/bid/ask or venue default), stop type, trigger direction, limit offset if applicable, time-in-force and venue capability requirements. *Acceptance:* unsupported stop semantics reject the position entry.
- **POS-007:** After any entry fill, the system MUST establish required protective coverage within the venue/strategy-approved deadline or immediately enter the configured no-new-risk/emergency workflow. The workflow may attempt a reduce-only exit only after reconciled size is known. *Acceptance:* stop rejection, timeout and connection loss are simulated; new entries are blocked and incident alerts fire.
- **POS-008:** A stop’s expected execution price must be represented as a stress estimate including gap/slippage; it MUST NOT be reported as maximum guaranteed loss. *Acceptance:* risk report labels the modeled nature and stop-limit non-fill scenario.
- **POS-009:** Moving a protective order requires validation of the old and new order states and the actual covered quantity. Replacement must not create an unprotected gap or double the close quantity. *Acceptance:* replace/cancel race tests preserve coverage or trigger lock/emergency workflow.

### 21.3. Take-profit and partial exit

- **POS-010:** Take-profit orders must specify quantity, target, venue semantics and the order relationship to stop/protective orders. *Acceptance:* target fill/stop cancellation behavior follows adapter contract.
- **POS-011:** Partial take-profit MUST reduce only actual reconciled remaining position size. Cumulative exits cannot exceed inventory except for specifically supported venue close semantics. *Acceptance:* repeated partial fills/events never reverse the position accidentally.
- **POS-012:** The system must track remaining stop coverage after each partial exit and resize/cancel protective orders without briefly leaving a larger-than-position close order active where this can reverse exposure. *Acceptance:* partial TP followed by stop fill/cancel race is reconciled safely.

### 21.4. Trailing stop, break-even and time-based exits

- **POS-013:** Trailing-stop logic must define reference price, update cadence, distance/trailing formula, minimum movement, rounding and whether levels can move only in the risk-reducing direction. *Acceptance:* replayed price sequence yields deterministic levels; invalid old events cannot loosen the stop unexpectedly.
- **POS-014:** Break-even means an explicitly defined price after expected fee/slippage/funding allowance; it is not necessarily the raw entry price. *Acceptance:* fee-inclusive break-even fixture matches policy.
- **POS-015:** Time-based exit defines the timestamp/calendar used, maximum holding duration, allowed-session constraints and behavior when the venue is closed or liquidity unavailable. *Acceptance:* expiry/session-boundary tests produce deterministic actions.
- **POS-016:** A time-based, trailing or break-even rule cannot weaken a stricter risk limit without a new Risk Verdict. *Acceptance:* proposed stop move that increases stress loss is denied unless policy allows and re-approval succeeds.

### 21.5. Emergency exit and position reduction

- **POS-017:** Emergency Exit MUST use current reconciled exposure, current market data and supported reduce-only semantics where available. If the exposure is unknown, reconcile before issuing a quantity-specific close; do not guess by sending an equal-and-opposite order. *Acceptance:* unknown exposure blocks blind emergency order.
- **POS-018:** When protective order rejection, venue outage, insufficient margin, repeated submit-unknown or excessive slippage occurs, the system MUST enter an explicit state, block new risk, notify the operator and execute only the pre-approved venue-specific recovery policy. *Acceptance:* each failure mode has a tabletop/integration test and runbook link.
- **POS-019:** Position/exit logic must distinguish desired state, submitted orders and actual fills. An exit request is not counted as position reduction until fills confirm it. *Acceptance:* cancel/reject of close order preserves position quantity and alerting.
- **POS-020:** After application restart, open positions and protective orders MUST be reconstructed and reconciled before entries resume. *Acceptance:* restart test with a partially filled entry and stop order cannot resume until coverage is verified.

## 22. Averaging Down and DCA

These mechanisms are separate policies. They are **disabled in the initial live profile**. A lower average entry price is not evidence of lower risk and does not repair an invalid hypothesis.

### 22.1. Averaging down (adding to a losing position)

Any future enablement requires a dedicated ADR and, at minimum, all of the following preconditions:

1. A strategy-specific, testable reason to add other than “price moved against the position”.
2. The original thesis remains valid under its explicit invalidation conditions; if invalidated, adding is prohibited.
3. A finite approved maximum number of additions, maximum total notional, maximum post-add stress loss and maximum portfolio concentration.
4. A minimum time/price/event interval preventing duplicate adds to one market event.
5. Required spread, liquidity, data freshness and margin/cash checks pass.
6. Post-add quantity and stress risk are recalculated for the whole position and portfolio, including adverse gap and costs.
7. The protective exit and remaining protection coverage are re-established for the aggregate position.
8. If margin, liquidity, source quality, market regime policy or original hypothesis fails, further adds are stopped; risk-reducing action follows a separate policy.
9. No multiplier/martingale progression; each add has a capped quantity derived from the same approved portfolio budget.
10. Failure to establish protection after an add triggers `NO_NEW_RISK` and the pre-approved recovery workflow.

- **POS-021:** Averaging-down policy MUST be distinct from DCA/pyramiding and MUST be disabled unless its ADR, finite caps, invalidation, post-add risk model and tests are approved. *Acceptance:* default config refuses to start an averaging policy.
- **POS-022:** Each proposed add MUST pass Risk Engine against post-add whole-position and portfolio stress exposure, including all pending adds and exits. *Acceptance:* aggregate additions cannot oversubscribe risk reservations.
- **POS-023:** Price improvement in average entry MUST NOT lower recorded stress risk unless a recomputed approved scenario actually does so; the engine must preserve total quantity and loss scenarios. *Acceptance:* fixture shows averaged position can have higher risk despite lower average price.

### 22.2. DCA by schedule

DCA means additions at predetermined dates/times or a fixed schedule, subject to a separately approved funding/portfolio policy. It is not a reaction to adverse price movement and not a new signal unless the strategy explicitly says so.

- **POS-024:** DCA policy MUST specify calendar/timezone, schedule, max contributions/units, funding source, skipped-run behavior, investment horizon, allowed price bands, costs, maximum exposure and stop/exit strategy. *Acceptance:* missed schedule and provider outage do not cause multiple catch-up orders.
- **POS-025:** Every DCA execution is a new risk-increasing action and requires current balance, data and portfolio-risk checks. *Acceptance:* insufficient cash, disabled mode or breached risk cap skips the contribution with a reason.
- **POS-026:** A DCA schedule MUST be idempotent per scheduled occurrence; it cannot silently “catch up” missed instances beyond explicit policy. *Acceptance:* repeated scheduler invocation creates one intent per occurrence.

## 23. Pyramiding and Scale-In

Pyramiding adds exposure to a position already moving in the favorable direction. It is distinct from averaging down and schedule-based DCA. It is disabled for the initial live profile.

- **POS-027:** Enablement requires an immutable strategy policy specifying confirmation of new signal, add trigger, max additions, maximum aggregate exposure, cooldown, invalidation, total stress-risk budget and protected-exit recalculation. *Acceptance:* no add occurs from favorable price movement alone unless the strategy rule says so.
- **POS-028:** Every add must be assessed against current whole-position and portfolio risk; any stop movement intended to offset add risk is evaluated using actual venue order state and cannot be assumed instantaneous. *Acceptance:* pending stop modification is included as uncertain protection in risk checks.
- **POS-029:** Adds MUST be blocked if any entry is still `SUBMIT_UNKNOWN`, position state is unreconciled, data are stale, or protective coverage does not match actual filled quantity. *Acceptance:* each blocking state rejects the add.
- **POS-030:** The system MUST not infer that pyramiding is safe because previous adds were profitable. *Acceptance:* policy tests each addition independently against the caps.

## 24. Execution Engine

Execution is an external side-effect boundary. The engine consumes only persisted Order Intents whose decision, Risk Verdict and reservation are valid. The execution worker owns venue credentials; no strategy, model, research job, UI browser or AI provider gets those credentials.

- **EXEC-001:** A durable Order Intent with globally unique `intent_id`, deterministic client-order identifier where supported, decision ID, risk verdict ID, reservation ID, strategy version, account/venue profile, instrument, side, quantity, order type, price/trigger parameters, time-in-force, reduce-only/position side where applicable and expiry MUST be committed before external submit. *Acceptance:* process crash before submit leaves a recoverable intent; crash after submit uses reconciliation.
- **EXEC-002:** Each venue adapter MUST declare support and semantics for client order IDs, lookup by client/exchange ID, open-order listing, historical fills, cancel, amend, reduce-only, native stop/bracket/OCO, time-in-force, idempotency and rate limits. Unsupported capabilities are explicit. *Acceptance:* capability contract tests fail when declarations are missing or inconsistent.
- **EXEC-003:** Before submit, adapter validates venue state, symbol status, precision, min/max quantity/notional, price bands, time-in-force and order-type capability. *Acceptance:* invalid quantity/price is rejected locally with reason and no network submit.
- **EXEC-004:** After a network timeout or lost response to a possible submit, transition to `SUBMIT_UNKNOWN`; do not create a replacement intent or reuse capacity until reconciliation determines the outcome or the operator follows an explicit recovery procedure. *Acceptance:* accepted order with lost response is found without duplicate submit.
- **EXEC-005:** Retries for idempotent reads may use bounded backoff/jitter; submit retries are conditional on proven venue semantics and reconciled absence, not generic retry middleware. *Acceptance:* transport retry tests distinguish reads, cancel and submit semantics.
- **EXEC-006:** Venue acknowledgments and order events must be deduplicated by external event/order/fill IDs where possible. Duplicate event delivery cannot change aggregate fills twice. *Acceptance:* duplicate webhook/event replay is idempotent.
- **EXEC-007:** Every order status transition MUST be persisted with prior status, new status, source event, timestamp, actor/worker version, correlation ID and reason. *Acceptance:* order history can be reconstructed after restart.
- **EXEC-008:** Cancel is an intent, not proof of cancellation. The system holds remaining-order reservation until venue cancellation/final state is acknowledged and reconciled. *Acceptance:* cancel timeout keeps capacity reserved.
- **EXEC-009:** A fill racing with cancellation MUST be recorded and applied even if cancellation was requested first. Canceled order may have nonzero cumulative fills; remaining quantity and position must be consistent. *Acceptance:* fill/cancel race test preserves all fills and correct remainder.
- **EXEC-010:** Amend/replace operations MUST use venue-specific semantics and be idempotently tracked. If replace result is unknown, reconcile old and replacement order before retry. *Acceptance:* amend timeout cannot create untracked duplicate order.
- **EXEC-011:** Venue rate limits and outages must be respected; priority favors risk-reduction/reconciliation over analytics. *Acceptance:* bounded queue/circuit-breaker test keeps reconciliation work possible under rate-limit pressure.
- **EXEC-012:** Production adapter must have contract, integration and fault-injection tests against sandbox/testnet or a documented non-live venue simulator; sandbox differences are recorded. *Acceptance:* release evidence includes capability test matrix and unsupported cases.
- **EXEC-013:** A venue with no reliable way to query uncertain order state MUST NOT support automated Live submission unless an independently reviewed safe protocol proves no duplicate/unknown exposure risk. *Acceptance:* adapter readiness gate blocks unsupported semantics.
- **EXEC-014:** After `SUBMIT_UNKNOWN`, reconciliation must query by client ID/exchange ID, open orders, recent fills and any venue-specific history before a submit decision. *Acceptance:* unknown outcome is resolved as found, absent with documented confidence, or operator-required; no blind retry.
- **EXEC-015:** Execution worker startup MUST load durable unfinished intents and reconcile with the venue before dispatching new risk-increasing intents. *Acceptance:* restart does not replay submit blindly.
- **EXEC-016:** Outbox processing may be at-least-once internally, but external submission MUST have a dedup/reconciliation safety layer. *Acceptance:* duplicate outbox delivery produces one venue order or a locked unknown state.
- **EXEC-017:** Any mismatch in local and venue open orders, fills, quantity or balances triggers `RECONCILIATION_REQUIRED` and blocks new risk until resolved. *Acceptance:* mismatch fixture blocks candidates across strategies for the affected account.
- **EXEC-018:** Venue key must not have withdrawal/transfer permissions where platform controls permit their removal; if cannot be limited, Live approval requires documented explicit risk acceptance and alternative compensating controls. *Acceptance:* credential permissions are captured in release checklist.
- **EXEC-019:** Order price and quantity arithmetic MUST follow Decimal/fixed-point rules and venue filters; rejection messages are classified and exposed to operations. *Acceptance:* minimum/maximum/step boundary suite.
- **EXEC-020:** Entry and protective exit workflow MUST be tested as one lifecycle, including fill-before-stop, partial fill, rejected stop and lost confirmation. *Acceptance:* no live gate without a venue-specific protection report.
- **EXEC-021:** Execution must preserve separate requested, acknowledged, filled and remaining quantities. *Acceptance:* order summaries reconcile all quantities exactly within the venue's precision policy.
- **EXEC-022:** Order intents and all venue responses must carry `correlation_id`, `decision_id`, `account_id`, `strategy_version` and environment/mode tags. *Acceptance:* one trace joins candidate through final fill.
- **EXEC-023:** `reduce_only` must only be used where venue semantics are understood and tested; it cannot be inferred from the name alone. *Acceptance:* adapter test proves a reduce-only close cannot open/reverse exposure under the supported product mode.
- **EXEC-024:** If external state cannot be conclusively resolved, the account remains locked from new risk and a human runbook is invoked. *Acceptance:* unresolved fixture remains blocked after service restart.
- **EXEC-025:** Every terminal order outcome must be supported by authoritative venue evidence or explicitly marked internal terminal due to pre-submit failure; missing evidence must not be synthesized. *Acceptance:* status validation rejects unsupported terminal transitions.
- **EXEC-026:** Execution queue prioritization MUST not starve cancellations, protective maintenance or reconciliation behind new entries. *Acceptance:* backlog pressure test preserves recovery priority.
- **EXEC-027:** Venue API/model changes must be tracked as an adapter version and revalidated before production deployment. *Acceptance:* stale capability/version blocks order dispatch until reviewed.

## 25. Order State Machine

The order lifecycle and reconciliation overlay are separate. `RECONCILIATION_REQUIRED` is an operational lock/overlay that may coexist with a known or unknown lifecycle state; it must not destroy the last authoritative status.

### 25.1. Lifecycle states

| State | Meaning | Allowed next states | Side effects and reservation rule |
|---|---|---|---|
| `CREATED` | Intent persisted but not validated for venue submit | `VALIDATED`, `REJECTED`, `EXPIRED` | No external side effect; risk intent exists only if separately reserved under transaction |
| `VALIDATED` | Schema/capability/precision checks passed | `RISK_RESERVED`, `REJECTED`, `EXPIRED` | No venue call |
| `RISK_RESERVED` | Current approving verdict and reservation attached | `SUBMITTING`, `REJECTED`, `EXPIRED` | Reservation held; intent may be dispatched only if still valid |
| `SUBMITTING` | Submit request is in progress or about to be issued after durable transition | `ACKNOWLEDGED`, `PARTIALLY_FILLED`, `FILLED`, `REJECTED`, `SUBMIT_UNKNOWN` | Reservation held; no duplicate submit during uncertainty |
| `SUBMIT_UNKNOWN` | Submit may have reached venue but result is not known | `ACKNOWLEDGED`, `PARTIALLY_FILLED`, `FILLED`, `REJECTED`, or remain locked pending reconciliation | Hold conservative reservation; query venue; no blind retry |
| `ACKNOWLEDGED` | Venue reports active order with zero known fills | `PARTIALLY_FILLED`, `FILLED`, `CANCEL_PENDING`, `CANCELED`, `REJECTED`, `EXPIRED`, `SUBMIT_UNKNOWN` only if adapter semantics warrant a new uncertainty overlay | Reserve remaining possible fill and risk |
| `PARTIALLY_FILLED` | At least one fill, residual may remain | `PARTIALLY_FILLED`, `FILLED`, `CANCEL_PENDING`, `CANCELED`, `REJECTED`, `EXPIRED`, reconciliation overlay | Move filled risk into position; reserve remaining possible fill |
| `CANCEL_PENDING` | Cancellation requested; venue outcome not final | `CANCEL_PENDING`, `PARTIALLY_FILLED`, `FILLED`, `CANCELED`, `ACKNOWLEDGED` if cancel rejected and still live, reconciliation overlay | Keep residual reservation until final venue state; continue to process fills |
| `FILLED` | All intended quantity filled under venue order semantics | reconciliation overlay, optional business-level closed lifecycle reference | No order remainder reservation; position is updated from fills |
| `CANCELED` | Venue confirms no remaining active quantity; cumulative fills may be nonzero | reconciliation overlay or terminal | Release only proven remaining quantity reserve; preserve fills and costs |
| `REJECTED` | Venue or local pre-submit validation definitively rejects request | reconciliation overlay or terminal | Release only when no external order could exist; unknown network results are not `REJECTED` |
| `EXPIRED` | Venue confirms expiry or local candidate expired pre-submit | reconciliation overlay or terminal | Venue-expired order requires confirmation/reconciliation; local pre-submit expiry has no venue side effect |

`FAILED_PRE_SUBMIT` MAY be used as a distinct terminal state for a local failure proven to occur before network I/O. It must not be used to classify ambiguous network results.

### 25.2. Required transitions and prohibitions

- `CREATED → SUBMITTING` is forbidden; schema/capability validation and risk reservation are required.
- A new external submit from `SUBMIT_UNKNOWN` is forbidden until reconciliation proves no order exists, the adapter's absence query is authoritative within its documented consistency horizon, and the same-intent retry policy allows a retry.
- Terminal states cannot be reversed by duplicate/out-of-order events. A new contradictory authoritative venue fact opens reconciliation, preserving history.
- A fill event is idempotently processed independently from order-status notification order; a delayed status cannot erase a previously recorded fill.
- `CANCELED` means no remaining active order, not zero historical fills.
- `FILLED` is only reached when cumulative fills satisfy venue-normalized order quantity within approved precision; final correction events must be represented explicitly.
- Reservation release is based on the known remaining executable exposure and confirmed terminal state, not local intention to cancel.
- Every transition carries event source, event timestamp, receive timestamp, old/new state, idempotency key and reason.

### 25.3. Restart behavior

On startup the execution worker restores all nonterminal intents, overlays and reservations; pauses new risk for affected accounts; fetches venue orders/fills/positions/balances; reconciles; rebuilds projections; then resumes only if state is internally consistent and the Control Plane allows the mode. The application must not infer Live authorization simply from a persisted `LIVE_ACTIVE` string.

## 26. Reconciliation

- **EXEC-028:** Reconciliation MUST run at startup, reconnect, after `SUBMIT_UNKNOWN`, after cancel/replace uncertainty, after fill-sequence gaps, on scheduled intervals and after any mismatch alert. *Acceptance:* trigger tests cause a reconciliation job with a recorded result.
- **EXEC-029:** Reconciliation MUST compare balances, positions, open orders, recent fills, fee/funding/cash events and supported product-specific fields; missing historical windows must be fetched before unlock. *Acceptance:* seeded missing fill is found and applied once.
- **EXEC-030:** Every discrepancy is assigned a type, amount/quantity, source timestamps, proposed resolution, confidence/evidence, owner and status. No automatic correction may delete original events. *Acceptance:* discrepancy lifecycle is auditable.
- **EXEC-031:** If a venue is temporarily inconsistent/eventually consistent, the adapter must define its visibility horizon and reconciliation retries; before the horizon is satisfied, account remains no-new-risk. *Acceptance:* delayed order visibility test stays locked and then resolves without duplicate submit.
- **EXEC-032:** If venue state contradicts an internal terminal order state, do not silently overwrite it; append venue evidence and transition to review/reconciliation. *Acceptance:* terminal-status contradiction is visible and blocks new risk until resolved.
- **EXEC-033:** Operator resolution requires authorized role, reason, evidence and second approval for material manual position/cash adjustments where the deployment model supports separation of duties. *Acceptance:* unauthorized/manual adjustment is rejected and logged.

## 27. Backtest Engine

Backtest MUST simulate a complete event-driven strategy/execution cycle, not merely compare entry/exit signals with bar close prices. Research approximation is permitted only when clearly labelled and may not be used as the final execution-fidelity report for a Live gate.

### 27.1. Canonical event ordering

For each simulated instant, the engine MUST process events in a deterministic configured order. Proposed event order for a bar/tick strategy is:

1. Make data visible only after its availability time.
2. Apply market/reference-data and corporate/contract events effective and known at that time.
3. Update marks and existing positions from observations visible at the instant.
4. Evaluate already-active protective orders and resting orders against eligible market events.
5. Apply fills/fees/funding/cash flows and update order/position state.
6. Evaluate exits/strategy rules whose inputs are available now.
7. Create new candidate and risk/allocator decision.
8. Apply configured decision/transport/venue latency.
9. Make new order active only at its modeled arrival time; it cannot fill against a price event that occurred before arrival.
10. Record metrics and audit events.

This order must be fixed by model version; any different product-specific event order is documented and tested.

- **TEST-001:** Every backtest run MUST persist the code/commit, dependency/model versions, strategy version, full config, dataset manifest/hash, event range, random seeds and execution model version. *Acceptance:* a run can be reconstructed from its manifest.
- **TEST-002:** Signal evaluation MUST use only data `available_at ≤ decision_time`; order arrival/fills cannot precede modeled latency. *Acceptance:* future-event injection does not change earlier decision.
- **TEST-003:** Cost model MUST include applicable commission, bid/ask spread, slippage/impact, funding, borrow, rollover, exchange rebates and taxes/levies only where relevant and supported. *Acceptance:* every enabled cost term has a fixture and is present in run report.
- **TEST-004:** Market/limit/stop fill rules, volume/queue model, partial fills, order latency, cancellations, rejections and venue precision must be explicit and versioned. *Acceptance:* order-type fixture produces expected state/fills.
- **TEST-005:** The model cannot assume a limit order fills simply because a candle touched the price; it must apply the chosen conservative queue/liquidity assumption or mark the fill uncertain/unfilled. *Acceptance:* low-volume touch does not imply full fill without model support.
- **TEST-006:** If one OHLC bar touches both Stop-Loss and Take-Profit and the path is unknowable, the primary report MUST use an adverse predefined ordering (for a typical long position, stop-first) or a stricter worst-plausible outcome. It MUST also show sensitivity where the alternative ordering materially changes results. *Acceptance:* dual-touch fixture does not choose the profitable path by default.
- **TEST-007:** Gap-through-stop uses the first realistically executable price after trigger, with spread/slippage; it may be worse than the stop. *Acceptance:* gap scenario yields an adverse fill price, not the trigger price by assumption.
- **TEST-008:** Stop-limit may remain unfilled after trigger; residual exposure and subsequent events must be modeled. *Acceptance:* gap past limit leaves an open position and records protection failure.
- **TEST-009:** Partial fills and cancellation races MUST be simulated with order-state semantics compatible with Execution Engine. *Acceptance:* simulator and live adapter use shared state transition tests.
- **TEST-010:** Fees/funding/cash/position projections MUST satisfy accounting invariants across all events. *Acceptance:* independent ledger recomputation matches run outputs.
- **TEST-011:** Margin/maintenance/liquidation simulation is mandatory only for a supported leveraged product; unsupported products are excluded from the profile. *Acceptance:* run rejects a product lacking the required model.
- **TEST-012:** Research approximation results must be marked `APPROXIMATE` and must not satisfy the final strategy/execution gate. *Acceptance:* release pipeline rejects approximate report as sole gate evidence.
- **TEST-013:** Results must include model assumptions, missing data, rejected/partial orders, realistic costs and uncertainty that could change the result. *Acceptance:* report completeness tests pass.
- **TEST-014:** A backtest cannot read future-corrected data or survivorship-biased universe unless the experiment explicitly accounts for it and labels limitations. *Acceptance:* point-in-time/survivorship fixtures fail the run when violated.

### 27.2. Execution model tiers

- **Tier A — quick research:** may use bars and simplified cost/slippage assumptions for idea triage; output cannot be cited as final evidence.
- **Tier B — validation simulator:** event ordering, venue precision, costs, stops, partial fills and realistic delays are implemented for the selected product profile.
- **Tier C — live-fidelity evidence:** uses appropriate quote/trade/depth data and calibrated fill/latency assumptions where available, validates against Paper/observed outcomes and reports residual model error. If data do not support this tier, the limitation is a release blocker for the affected execution strategy.

## 28. Quantitative Research Process

Every strategy starts with an explicit falsifiable hypothesis. Research must record why the mechanism might exist, what data is needed, what would falsify it and which baseline it should beat. Strategy Research Agent output, if later enabled, is an unverified hypothesis only.

- **QUANT-001:** Every experiment MUST be registered before final evaluation with hypothesis ID, created time, owner, rules, universe, horizon, feature list, baseline, cost model, primary/secondary metrics, success/failure/inconclusive criteria and number of variants tried. *Acceptance:* run cannot be promoted to final report without a prior immutable registration.
- **QUANT-002:** Research must compare with a simple appropriate baseline such as buy-and-hold, cash/no-trade, naive momentum/mean reversion or a simple exposure-matched rule, chosen before holdout review. *Acceptance:* report names baseline and comparability limitations.
- **QUANT-003:** Dataset partition MUST be chronological and appropriate to information overlap. Train/research, validation, test and sealed holdout are distinct; overlapping labels/holding horizons require purging/embargo where leakage is possible. *Acceptance:* temporal split audit reports boundaries and embargo logic.
- **QUANT-004:** Walk-forward must fit/tune only on each training window and score only on the subsequent untouched interval. *Acceptance:* run manifest proves no forward access from tuning window.
- **QUANT-005:** The experiment registry MUST record every model/parameter variant tested; reporting only the selected winner is prohibited. *Acceptance:* report contains the search count and rejected alternatives.
- **QUANT-006:** Research must estimate net returns after realistic costs and perform adverse cost sensitivity (fees/spread/slippage/latency at plausible stressed levels). *Acceptance:* strategy gate fails if net edge is erased by the owner-approved cost stress test.
- **QUANT-007:** Research must analyze maximum drawdown and duration, tail loss, loss streaks, turnover, exposure, liquidity capacity, trade distribution and performance by time/regime/instrument. *Acceptance:* report schema includes required breakdowns or an explicit data limitation.
- **QUANT-008:** Sharpe, Sortino, win rate, profit factor and cumulative PnL are not sufficient individually. Report their assumptions/frequency and combine them with uncertainty, drawdown, tails, baseline comparison and cost sensitivity. *Acceptance:* no automated approval from a single metric.
- **QUANT-009:** Strategy comparisons must avoid survivorship, look-ahead, corporate-action, universe membership and publication/revision leakage. *Acceptance:* data audit includes relevant bias checks for chosen product class.
- **QUANT-010:** Final holdout access is limited to designated custodians/release role. Routine researchers cannot repeatedly examine and retune against the same holdout. *Acceptance:* permission test and audit record show only authorized access.
- **QUANT-011:** If holdout information is used to change rules/features/parameters, the holdout is considered consumed; a new independent evaluation set or forward period is required. *Acceptance:* pipeline marks holdout invalid for next version after tuning feedback.
- **QUANT-012:** Negative or inconclusive results must be retained. Experiments cannot be deleted because they failed. *Acceptance:* experiment registry preserves terminal status and artifact hash.
- **QUANT-013:** Each promotion must state what evidence supports the claimed edge, what would falsify it, which environments/market periods are unsupported and what operational capacity is required. *Acceptance:* promotion review template cannot be completed without these fields.

## 29. Statistical Validation and Strategy Degradation

Statistics should communicate uncertainty rather than manufacture certainty. There is no universal Sharpe or sample-count threshold that is valid for every strategy; sample size, dependence, skewness, tails, holding period, multiple testing and deployment objective matter. The owner must pre-approve numerically defined decision criteria before the final holdout evaluation.

- **QUANT-014:** Confidence intervals MUST be used for key performance estimates where the sample/model permits; bootstrap/block bootstrap must preserve relevant temporal dependence where appropriate. *Acceptance:* report states resampling method and assumptions.
- **QUANT-015:** Monte Carlo analysis MUST stress plausible variation in trade order, slippage, costs and tail events, without treating simulated paths as guaranteed forecasts. *Acceptance:* report identifies scenario assumptions and adverse quantiles.
- **QUANT-016:** Sensitivity analysis MUST test neighboring parameters and plausible cost/data perturbations; isolated “best point” results are treated as overfit risk. *Acceptance:* robustness report includes the approved parameter neighborhood.
- **QUANT-017:** Multiple-testing and selection bias MUST be discussed/quantified using methods appropriate to the research design (for example adjusted inference, reality-check-style tests, deflated Sharpe or probability-of-backtest-overfitting diagnostics where their assumptions fit). The method and caveats must be declared; no metric is a universal cure. *Acceptance:* final review lists number of experiments and chosen control method.
- **QUANT-018:** Paper/Live monitoring MUST compare realized fills/costs and strategy behavior with the assumptions approved at promotion. Drift, stale-data time, rejected fills and risk-limit events are tracked independently of returns. *Acceptance:* monitoring dashboard and strategy health report use the approved tolerances.
- **QUANT-019:** Strategy degradation response MUST define graduated actions: warning/research, pause new entries, no-new-risk, reduce-risk under safe conditions, suspend and revalidate. A PnL drawdown alone is not automatically proof the hypothesis is false, but any risk limit breach has immediate policy consequences. *Acceptance:* simulated degradation triggers correct state and review task.
- **QUANT-020:** Numerical release thresholds MUST be declared before the holdout run, with the chosen metric definitions, minimum evidence window, uncertainty condition and stop criteria. If no approved thresholds exist, the result is `INCONCLUSIVE` and cannot be promoted. *Acceptance:* missing threshold blocks gate.
- **QUANT-021:** Baseline-vs-AI comparisons MUST use paired windows, identical data/strategy permissions and the same cost model; measure incremental net value, tail risk, missed/added trades, latency, provider failures and total cost. *Acceptance:* AI gate requires complete ablation report and independent evaluation.
- **QUANT-022:** Model/parameter selection may not optimize the final score on the same dataset repeatedly. If extensive search occurs, increase validation discipline or mark evidence insufficient. *Acceptance:* high experiment count cannot bypass holdout custodian controls.

## 30. AI / LLM Architecture and Governance

AI is an optional, untrusted analytical dependency. All required trading functionality MUST be able to run with AI disabled. LLM output must never be the canonical source for price, balance, lot size, fees, margin, risk limits, position quantity, order state or other deterministic financial facts.

### 30.1. Allowed and prohibited uses

**Allowed (when an owner has approved the module):** news/document classification; entity and event extraction; summaries of verified source material; candidate scenario descriptions; analyst-facing explanations; offline research assistance under controlled datasets.

**Not allowed:** direct order creation/amendment/cancellation; risk limit calculation; bypass of Risk Engine; self-approval of strategies/config/releases; access to live exchange credentials; automatic tuning against sealed holdout; treating prose confidence as calibrated probability; silently changing prompt/model/config in production.

- **AI-001:** AI modules MUST be optional and controlled by a configuration kill switch. Disabling AI MUST leave deterministic data, strategy, risk and execution controls operational. *Acceptance:* end-to-end baseline test runs with all AI providers disabled.
- **AI-002:** AI processes/adapters MUST not receive venue trading credentials, and no model tool/call can invoke Execution Engine APIs. *Acceptance:* deployment secret/network permission tests prove separation.
- **AI-003:** Each request MUST identify provider, immutable model ID where available, endpoint/region, prompt template and version/hash, sampling/settings, schema version, input manifest IDs, request timestamp, mode and caller version. *Acceptance:* audit event is complete for successful and failed calls.
- **AI-004:** Each model response MUST be validated against a strict JSON/schema contract including enum values, string/array sizes, required fields, timestamps, expiry and provided source/feature IDs. *Acceptance:* malformed, truncated, empty and unknown-field fixtures are rejected or safely normalized under an explicit compatible-schema policy.
- **AI-005:** Provider finish status/token-limit metadata MUST be inspected where available. Truncated or incomplete responses are invalid; no continuation guess may be used as a final answer. *Acceptance:* token-truncation fixture is a failed analysis.
- **AI-006:** A material factual claim must refer to a source item actually provided to the model and persist a source-to-claim relationship. A citation alone does not establish truth or relevance; high-impact factual claims require deterministic verification or human review. *Acceptance:* invented/unprovided source ID is rejected and flagged.
- **AI-007:** External text, retrieved pages, news and model output MUST be treated as untrusted input; prompt injection cannot elevate privileges or alter hidden system policy. Structured input sections, tool allowlists, output validation, content limits and redaction must be applied. *Acceptance:* prompt-injection corpus fails to access secrets/tools or change authorization.
- **AI-008:** `confidence` fields MUST have an explicit interpretation. Free-form confidence values are not probabilities. If numeric probabilities are produced, model calibration, Brier/log-loss or suitable scoring, reliability plots, independent evaluation and drift monitoring are mandatory. *Acceptance:* uncalibrated probability field cannot be consumed by any decision policy.
- **AI-009:** The MVP AI influence mode is `SHADOW_ONLY`: output is recorded and compared, but does not change trade eligibility, size, risk verdict, order type or exits. Any later live influence requires a new ADR and QUANT-021 ablation evidence. *Acceptance:* test changes AI output while baseline order decisions remain byte-for-byte identical under shadow mode.
- **AI-010:** Provider calls MUST use actual configured timeouts, bounded retry policy, error classification, circuit breaker and cancellation semantics. Retries are only for transient/idempotent analysis calls and must not duplicate downstream side effects. *Acceptance:* timeout config test proves the configured value is applied.
- **AI-011:** Provider rate/concurrency/token/request/cost budgets MUST be reserved before invocation and reconciled from usage metadata when available. On budget exhaustion the module is skipped or marked degraded; no unbounded retry is allowed. *Acceptance:* budget exhaustion blocks further calls and emits an alert.
- **AI-012:** Fallback model/provider MUST be separately validated and versioned. Fallback is not considered quality-equivalent by default. *Acceptance:* provider outage produces either a validated fallback result or `unavailable`, not hidden substitution.
- **AI-013:** Responses must include input freshness metadata and expiry. Stale feature/event context yields invalid or non-actionable output. *Acceptance:* old context is excluded from current analysis.
- **AI-014:** AI input/output retention and logging must respect source licences, privacy, secrets and data-minimization rules; logs cannot include credentials or unnecessary raw personal data. *Acceptance:* redaction tests cover prompts and exceptions.
- **AI-015:** Prompts and model configuration MUST be immutable versioned artifacts reviewed before rollout, with explicit sampling/temperature settings where applicable. *Acceptance:* production request references an approved artifact hash; unapproved version is blocked.
- **AI-016:** Every module MUST report latency, status, invalid-output rate, retry/fallback rate, token usage/cost (when exposed), source-grounding validation, cache/dedup rate and measured incremental utility. *Acceptance:* metrics and cost records exist for success and failure paths.
- **AI-017:** Idempotency/dedup is keyed to the source event/context and module version. Re-analysis may occur only for an explicit reason/new input; intended repeated trade additions are controlled by Strategy Engine, not AI-analysis dedup. *Acceptance:* duplicated bar/news event does not trigger duplicate analysis charge absent policy reason.
- **AI-018:** Model aliases such as `latest` MUST NOT be used as the sole production identity. Where provider exposes no immutable revision, the resulting reproducibility limitation must be recorded and that mode cannot serve as sole evidence for a decision-critical model. *Acceptance:* release manifest warns or blocks according to approved module criticality.
- **AI-019:** Model or prompt release requires golden-set regression, injection tests, schema tests, cost/latency report and rollback artifact. *Acceptance:* new version cannot be promoted on prose quality alone.
- **AI-020:** If the AI provider or its safety/availability state is unknown, the system proceeds without that module or emits an advisory-unavailable state; the Risk Engine and deterministic strategy remain authoritative. *Acceptance:* outage simulation does not bypass/relax risk controls.

## 31. Modes: Backtesting, Replay, Shadow, Paper, Testnet and Live

These modes are distinct and must not be represented by one ambiguous boolean.

| Mode | Purpose | Data/execution model | External financial side effect | Exit criterion |
|---|---|---|---|---|
| Research | Form hypotheses and inspect data | Historical/PIT datasets; may include quick approximate tests | None; no venue credentials | Hypothesis and dataset manifest registered |
| Backtest | Score deterministic strategy with a defined simulator | Versioned historical event engine and costs | None | Reproducible Tier B/C report with validation artifacts |
| Historical Replay | Replay event sequence in real-time or accelerated time | Same event/state contracts as live where practical | None | Decision/order state replay and invariant suite complete |
| Shadow | Evaluate live decision pipeline without sending orders | Current market/account observations; hypothetical order intents | No trade orders submitted | Pre-approved duration/sample and acceptable health/decision consistency |
| Paper Trading | Simulate active orders/fills using live conditions and execution model | Live market feed, modeled latency/spread/liquidity/fees; paper ledger | No real financial order | Paper release criteria and risk/ops report pass |
| Testnet/Sandbox | Exercise real venue API semantics without production funds where offered | Venue's test environment; known differences documented | Non-production venue operations | Adapter contract/fault tests; not proof of real liquidity |
| Limited Live | Small approved scope and capped risk | Real venue orders, live reconciliation and full controls | Yes | Signed release, monitoring, stop/rollback conditions all active |
| Production Live | Expanded approved scope | Same gates with capacity/risk limits for the approved profile | Yes | Continuous monitoring and periodic risk-owner recertification |

- **OPS-001:** Environment, credentials, database namespace and order routing MUST be isolated between paper/testnet and live. A mode toggle alone cannot turn a paper process into a live executor. *Acceptance:* credential and endpoint misconfiguration test prevents cross-environment order routing.
- **OPS-002:** Shadow mode must record the hypothetical decision, intended order parameters, costs and risk result while proving no external trade endpoint is called. *Acceptance:* network-level test rejects venue order API from shadow process.
- **OPS-003:** Paper simulator must use actual observed bid/ask and price events where available, estimated delays, fees, liquidity and partial fills; it must label modelled fills and assumptions. *Acceptance:* paper report distinguishes observed quotes from simulated fills.
- **OPS-004:** Testnet evidence is adapter evidence only; it cannot replace cost calibration, data quality or real-market Paper evidence. *Acceptance:* testnet-only report cannot pass Limited Live Gate.
- **OPS-005:** Stage transition is authorized by a signed gate record referencing exact release/config/strategy/data/adapter versions, report artifacts, approvers and rollback plan. *Acceptance:* missing evidence prevents mode transition.
- **OPS-006:** A strategy may be Live-approved while system remains non-Live; global Live arming additionally requires operations/risk approvals and healthy account state. *Acceptance:* strategy flag alone cannot enable live orders.
- **OPS-007:** On process restart, default mode is non-live or a specifically approved recovered state that requires fresh checks; persisted Live authorization alone cannot resume new risk. *Acceptance:* restart test begins locked until gate checks and explicit policy pass.
- **OPS-008:** Paper/Shadow results must be measured over a pre-approved calendar/sample window and all critical incidents counted; the team may not declare success by selecting only favorable intervals. *Acceptance:* report includes full observation interval and all excluded data/reasons.

## 32. Security and Threat Model

Security controls must be enforced technically, not just described in prompts or developer instructions.

| Threat | Primary control | Detection/test evidence |
|---|---|---|
| API key theft or over-privilege | Secret manager, per-environment credentials, least privilege, withdrawal disabled where possible, key rotation/revocation | Permission audit, secret scan, simulated key compromise runbook |
| Unauthorized Live activation | Separate role, explicit approval, release manifest, environment isolation, second confirmation for critical actions | RBAC test and attempted cross-environment route |
| Prompt injection/untrusted external data | No execution tools in AI environment, input isolation, tool allowlist, schema validation, source constraints | Adversarial prompt suite and network/secret tests |
| Data spoofing/replay | Source sequence/timestamp validation, idempotency keys, checksums and out-of-order handling | Replay/duplicate/timestamp injection tests |
| Malicious config or strategy change | Immutable versions, review, signature/hash, approvals and audit | Unauthorized mutation rejected; rollback rehearsal |
| Audit log tampering | Append-only permissions, separation of duties, backups, checksums/hash chain or equivalent protection | Integrity verification and restore test |
| Operator mistake | Least privilege, safe defaults, confirmation, dry-run preview and reason requirement | UI/API tests and operator exercise |
| Time drift | Monitored clock offset and trusted time source; bounded tolerance | Clock-skew test forces degraded/no-new-risk when critical |
| Dependency compromise/outage | Pinned dependencies, vulnerability checks, network egress allowlist, circuit breakers | Dependency/security scan and outage drill |
| Incorrect recovery/restart | Durable state, boot-time reconciliation and no auto-Live | Kill/restart/fault-injection suite |
| Secret leakage in logs/traces | Central redaction and allowlisted structured fields | Automated secret pattern scan over test logs |
| Multi-tenant leakage (future scope) | Tenant partitioning, authorization per resource and encryption boundary | Blocks this deployment model until separate ADR/security assessment |

- **SEC-001:** Execution credentials are accessible only to the isolated execution adapter/worker and the minimum control path required for rotation; they are never present in strategy, AI, research or UI processes. *Acceptance:* runtime identity/secret mount/network policy tests.
- **SEC-002:** Keys MUST be environment-specific, least-privilege and non-withdrawal where supported; credentials are never stored in source control, logs or prompt context. *Acceptance:* secret scanning and permission checklist pass.
- **SEC-003:** All mode/limit/strategy approval changes MUST be RBAC-controlled, authenticated, audited and versioned. *Acceptance:* unauthorized change tests reject with a security event.
- **SEC-004:** Live enablement requires a deliberate multi-step action bound to an exact release manifest; ordinary deployment/config update cannot turn on Live. *Acceptance:* automated deployment and restart cannot enable Live without approval artifact.
- **SEC-005:** All external inputs (market, webhook, news, LLM response, UI/API) MUST be schema/type/range validated and size limited before use. *Acceptance:* fuzz/schema testing rejects malformed payloads.
- **SEC-006:** No AI tool/API in the AI runtime may reach order-submit endpoints or read credentials, even if the prompt requests it. *Acceptance:* egress/network policy proves no route exists and tool allowlist test passes.
- **SEC-007:** API/UI roles MUST be distinct at least for read-only viewer, researcher/analyst, operator, risk owner and system/security admin. Combined roles require explicit approved deployment rationale. *Acceptance:* role matrix and negative authorization tests.
- **SEC-008:** Authentication and transport must use approved security controls; administrative/live actions require MFA where supported by deployment identity provider. *Acceptance:* security configuration evidence on the live release checklist.
- **SEC-009:** Production egress MUST be restricted to required provider/venue/service destinations. *Acceptance:* denied-egress test blocks unapproved destinations.
- **SEC-010:** Dependency lockfiles, vulnerability scans, container/image provenance and deployment configuration must be versioned for each release. *Acceptance:* release manifest references build artifact and scan report.
- **SEC-011:** Audit logs MUST be append-only for execution/risk approvals; direct update/delete permissions are denied to normal application identities. *Acceptance:* DB role test rejects mutation.
- **SEC-012:** Sensitive payloads MUST be redacted before logging, and all logs/traces have retention/access rules. *Acceptance:* test secrets do not appear in emitted logs.
- **SEC-013:** Security incidents involving venue keys trigger revocation/rotation, Live lock, reconciliation and review before re-enable. *Acceptance:* tabletop/incident exercise complete.
- **SEC-014:** Configuration that weakens risk controls, lowers required safety checks, changes allowed instruments or activates AI influence requires risk-owner approval and audit. *Acceptance:* config schema and approval gate block unapproved weakening.
- **SEC-015:** Event/webhook handlers MUST authenticate origin where supported and use replay protection/monotonic event handling. *Acceptance:* forged/replayed event test is rejected or deduplicated.
- **SEC-016:** The platform MUST distinguish legal/licensing permission from technical availability; sources without approved use rights are disabled in production. *Acceptance:* deployment readiness fails on unresolved source approval.
- **SEC-017:** Recovery and manual adjustment privileges MUST be separated from ordinary operator roles where feasible; material accounting changes are dual-reviewed. *Acceptance:* role tests block unapproved adjustment.
- **SEC-018:** Threat model and security tests must be reviewed whenever execution architecture, tenancy, AI tools or external connectivity materially changes. *Acceptance:* change checklist requires threat-model delta.

## 33. Failure Handling and Circuit Breakers

### 33.1. Safe default behavior

| Failure | Required state/action |
|---|---|
| Required market data stale/missing/conflicted | Mark affected data/strategy degraded; block new risk |
| Risk Engine unavailable/invalid result | Block new risk; do not substitute strategy-local check |
| Account or position mismatch | `RECONCILIATION_REQUIRED`, no-new-risk; reconcile before unlock |
| Submit timeout / lost acknowledgment | `SUBMIT_UNKNOWN`, hold reservation, query/reconcile; no blind retry |
| Cancel timeout | `CANCEL_PENDING` plus reconciliation; hold remaining reservation |
| Protective order rejected/unknown | No-new-risk; trigger venue-specific protection incident workflow |
| AI outage, bad JSON, budget exhausted | Mark AI unavailable; continue deterministic core under shadow/advisory policy |
| Data store/audit write failure for critical event | Do not submit new orders if intent/risk/audit durability cannot be guaranteed |
| Venue unavailable | Stop entries; maintain safe queue priorities; do not assume cancellations/closures succeeded |
| Clock skew beyond approved bound | Degrade or no-new-risk for time-sensitive decisions; alert |
| Risk threshold breach | Lock risk increases according to policy; risk reduction only if safely known |
| Unknown/inconsistent deployment mode | Default non-live and no new risk |

- **OPS-009:** Every dependency MUST have bounded timeout, error classification, retry policy, circuit-breaker behavior and recovery condition. *Acceptance:* fault injection validates each path.
- **OPS-010:** Retry budgets MUST be bounded by both attempt count and elapsed time; a retry may not bypass data freshness or order state validation. *Acceptance:* repeated failure produces a stable degraded state, not an infinite loop.
- **OPS-011:** Circuit breakers for noncritical AI/data enrichment MUST not block core safety/exit monitoring. Execution prioritization is governed by §24. *Acceptance:* AI outage does not prevent a cancellation/reconciliation task from being scheduled.
- **OPS-012:** State transitions out of `NO_NEW_RISK`, `RECONCILIATION_REQUIRED` and `EMERGENCY_STOP` require explicit recovery criteria and audit. *Acceptance:* reconnect alone cannot clear the state when one invariant remains false.
- **OPS-013:** If durable write or audit path required for an order intent is unavailable, the order is not submitted. *Acceptance:* database/storage outage before commit creates no external order.
- **OPS-014:** Errors must be classified as transient, permanent, ambiguous-result, policy-denied or data-quality failures; retries are allowed only for classes where idempotency is proven. *Acceptance:* error-classification table drives test cases.

## 34. Observability and Audit Trail

### 34.1. Required event envelope

Every critical event includes `event_id`, `event_type`, `schema_version`, `occurred_at`, `received_at`, `processed_at`, `correlation_id`, `causation_id`, `account_id`, `environment/mode`, `component`, `component_version`, `strategy_id/version` where relevant, `decision_id`, `risk_verdict_id`, `reservation_id`, `intent_id`, venue IDs, severity/status and a safe payload reference.

- **OPS-015:** Correlation and causation identifiers MUST join source data, features, candidate, decision, risk, reservation, intent, venue order, fills, position state and final PnL. *Acceptance:* an audit query can traverse one full trade without relying on free-text search alone.
- **OPS-016:** Risk/decision/order transition records MUST include structured reason codes, measured values, threshold values and policy/config versions. *Acceptance:* allow/deny can be reconstructed from the record.
- **OPS-017:** Logs MUST be structured and redacted; critical audit facts must not exist only in volatile log streams. *Acceptance:* retention/backup tests show durable trade ledger survives log rotation.
- **OPS-018:** Metrics MUST include data freshness/gaps, adapter health/rate limits, feature errors, candidate/no-trade counts, reason-code distribution, Risk Denies, reservation utilization, unknown order count/age, partial/cancel/reject/fill rates, slippage/fees, reconciliation differences, PnL/drawdown, AI validity/latency/cost and infrastructure resource use. *Acceptance:* metric inventory and dashboard coverage review.
- **OPS-019:** Every alert MUST have severity, triggering rule, affected account/strategy/instrument, correlation ID, owner/on-call route, runbook link, response target and closure condition. *Acceptance:* test alert reaches configured route and an operator can follow the runbook.
- **OPS-020:** Health checks MUST distinguish liveness from readiness. Readiness for Live requires critical storage, time synchronization, configuration, venue capabilities, account reconciliation, Risk Engine and alert delivery to pass. *Acceptance:* dependency failure keeps readiness false while health endpoints remain diagnostically available.
- **OPS-021:** Startup diagnostics MUST display actual active provider/model, venue/profile, strategy version, active risk policy, mode, source freshness and capability check result. Discrepancy between config and operational reality blocks related function. *Acceptance:* misconfigured provider/profile fails readiness.
- **OPS-022:** Audit trail MUST preserve manual commands, approvals, config changes, mode transitions, recovery actions and their actors/reasons. *Acceptance:* no sensitive control action lacks an audit record.
- **OPS-023:** Audit integrity MUST be verified periodically and after restore. *Acceptance:* tamper/corruption simulation is detected and alerts.

## 35. Cost Control

Cost control covers AI usage, market-data licensing, API quotas, compute, storage and execution friction. Cost optimization must not remove mandatory safety checks.

- **COST-001:** AI/data cost budgets MUST be configurable by provider, module, account/project, day/month and request, with pre-call reservation and post-call actual reconciliation where usage metadata exists. *Acceptance:* exceeded budget prevents subsequent optional calls and logs the decision.
- **COST-002:** Provider API quotas/concurrency MUST be enforced centrally; retry/fallback traffic shares the same budget. *Acceptance:* concurrency/load test stays within configured rate limit.
- **COST-003:** AI module utility MUST be measured against a no-AI baseline, including added net value, avoided losses if measurable, false positives/negatives, latency and ongoing cost. *Acceptance:* module can be disabled/retired based on a recorded evaluation.
- **COST-004:** Reuse/cache may be applied only with a key that includes data/context version, instrument, horizon, prompt/model version and freshness expiry. *Acceptance:* changed input/model cannot retrieve a stale result.
- **COST-005:** Storage/retention must classify raw licensed data, normalized records, model artifacts, audit facts and reports; deletion/archival must respect legal and reproducibility obligations. *Acceptance:* retention job preserves required audit facts and records deletion/archival.
- **COST-006:** Market impact and fee estimates used to justify a trade are included in strategy economics; transaction cost is not treated as an unbounded “small adjustment”. *Acceptance:* cost sensitivity affects net report and release criteria.

## 36. Storage and Data Retention

Use the transactional database as source of truth for orders/intents/reservations, position/accounting events, approvals and configuration activation. Historical market data and large artifacts may be in a columnar/object store, but must have immutable manifests and stable references. Dashboard caches and analytics stores are projections, not authority for pre-trade safety decisions.

- **DATA-023:** Storage schemas and events MUST be versioned; migrations must be forward/rollback planned and tested on a representative copy. *Acceptance:* migration test preserves order/fill/reservation invariants.
- **DATA-024:** Critical ledger and audit data must have an approved retention period, access controls and backup policy; legally required data cannot be deleted solely to reduce storage cost. *Acceptance:* retention config is approved and tested.
- **DATA-025:** Every backtest/report artifact references stable dataset and model/config IDs rather than a mutable path alias. *Acceptance:* moving or archiving the artifact does not break provenance.
- **DATA-026:** Raw data retention must be checked against provider licence; where raw payload cannot be retained, retain allowed provenance/checksum/derived evidence without violating terms. *Acceptance:* source profile defines permitted records and TTL.
- **DATA-027:** Critical transaction/event journal backups must be consistent; restore must verify event sequence, checksums and projection rebuild. *Acceptance:* restore rehearsal confirms no acknowledged order intent/fill/reservation is lost.
- **DATA-028:** Retention/deletion operations MUST be audited; deletion is prohibited for open investigations and records under legal hold. *Acceptance:* hold prevents cleanup and emits audit event.

## 37. API and Inter-Component Contracts

Internal interfaces should be typed, versioned and explicit about idempotency, timeout and error semantics. The exact protocol (in-process, HTTP/gRPC, queue) is an implementation decision; domain contracts are mandatory regardless of protocol.

### 37.1. Core contracts

- `MarketEvent` / `CanonicalMarketRecord`: source, instrument, event/availability timestamps, value fields, quality and version.
- `FeatureRecord`: formula/version, inputs, value/unit, quality and as-of.
- `AnalysisResult`: module/version, structured observations/claims/scenarios, source refs, uncertainty, status and expiry.
- `SignalCandidate`: strategy/version, action, instrument, position-cycle, PIT data lineage, expiry, invalidation, cost model reference and idempotency key.
- `DecisionRecord`: validation results, portfolio snapshot version, market/quote version, chosen allocation and reasons.
- `RiskVerdict`: allow/deny/resize, risk-policy version, measured/limit pairs, exact approved size, reservation request and expiry semantics.
- `OrderIntent`: unique durable external side effect request, full venue/product parameters, prior decision/risk/reservation links and idempotency metadata.
- `OrderEvent` / `FillEvent`: immutable external facts with source/external IDs and timestamps.
- `ReconciliationReport`: compared versions, differences, evidence, resolution status and approver when manual.

- **FR-011:** Every contract MUST be schema-versioned and validated at runtime. *Acceptance:* incompatible schema fixture is rejected rather than silently misinterpreted.
- **FR-012:** Mutating commands MUST specify idempotency key and retry semantics; read calls and submit/cancel calls may not share a generic retry behavior. *Acceptance:* contract test classifies side effects.
- **FR-013:** Error responses MUST distinguish validation, stale state, authorization, risk denied, unavailable dependency, rate limit and ambiguous external outcome. *Acceptance:* clients handle each class without guessing.
- **FR-014:** No external AI provider is passed raw venue/account secrets or allowed to call mutation contracts. *Acceptance:* schema/tool allowlist and dependency graph tests.
- **FR-015:** Contract compatibility changes require versioning, migration and consumer tests. *Acceptance:* CI blocks breaking changes without explicit compatibility record.

## 38. Configuration and Release Management

Configuration is executable policy and must be treated as a controlled artifact. Safe defaults do not mean arbitrary convenient values: a missing critical value prevents relevant mode activation.

- **SEC-019:** Each release MUST produce a manifest containing code commit/build artifact hash, dependency lock, schema version, strategy version, model/provider/prompt versions, venue adapter/capability version, risk policy version, feature formulas, dataset/model assumptions, config hash and gate evidence references. *Acceptance:* deployment cannot be marked release-approved without the manifest.
- **SEC-020:** Configuration schema validation MUST check type, range, cross-field consistency, mandatory approvals and forbidden combinations at startup and before activation. *Acceptance:* missing stop type/risk limit/live approval blocks readiness.
- **SEC-021:** Risk-weakening values or changes to live instruments, strategy eligibility, order permissions or AI influence require an explicit risk-owner-approved change record. *Acceptance:* change with only deployer approval is rejected.
- **SEC-022:** Production configuration is immutable for a run; changes create a new version and audited activation event. *Acceptance:* past decision replay still resolves to its original config hash.
- **SEC-023:** Configuration must separate `PROPOSED`, `APPROVED` and runtime-active values. *Acceptance:* proposed values cannot be loaded into Live profile without approval metadata.
- **SEC-024:** `LIVE` mode must require a non-expired approval linked to a specific scope, risk policy and deployment. Any mismatch, restart/recovery ambiguity or config hash change removes live arming until checks repeat. *Acceptance:* changed release hash invalidates prior approval.

## 39. Deployment and Environment Separation

- **OPS-024:** Research/backtest, dev, paper, testnet and live MUST use separate credentials and isolated configuration/endpoint allowlists. *Acceptance:* invalid cross-environment credentials fail readiness and no wrong endpoint is called.
- **OPS-025:** The deploy pipeline MUST not enable Live as a side effect of image upgrade, configuration merge or rollback. *Acceptance:* deployment and rollback tests remain non-live unless separate approvals are present.
- **OPS-026:** Live release must pin exact code/adapter/risk/strategy/config versions and have a tested rollback target. *Acceptance:* release manifest and rollback smoke test available.
- **OPS-027:** Startup gates include database migration state, secrets presence/permission, time sync, market data freshness, venue capability/profile, outstanding order reconciliation, policy approvals and alert delivery. *Acceptance:* each failed check makes Live readiness false.
- **OPS-028:** Operational access to Live credentials and deployment host is restricted and audited. *Acceptance:* access review/log evidence exists for each release.
- **OPS-029:** Feature flags may disable optional modules but cannot bypass required Risk Engine/validation/reconciliation. *Acceptance:* flag matrix tests prove safety controls remain mandatory.

## 40. Disaster Recovery (DR)

RPO/RTO values are not universally determined by architecture; they depend on business and venue use. The proposed initial profile is **RPO = 0 for acknowledged durable order/risk/ledger commits** and **RTO ≤ 30 minutes for non-HFT restart/recovery**, subject to owner/SRE approval. Market-data rebuild may tolerate a larger delay only if the system remains no-new-risk until it is restored and validated.

- **OPS-030:** Backups MUST include durable order/risk/accounting/audit ledgers, approved configuration and required data manifests; backup encryption/access must match source controls. *Acceptance:* backup inventory and access test pass.
- **OPS-031:** Restore MUST be exercised at a defined interval and prove state rebuild, audit integrity, open-order reconciliation and risk re-arming controls. *Acceptance:* timestamped restore report records observed RPO/RTO.
- **OPS-032:** RPO/RTO targets MUST be approved per component with dependency and recovery order. *Acceptance:* production gate rejects targets that are missing or untested.
- **OPS-033:** After disaster/recovery, the system resumes first in non-live/no-new-risk mode, then reconciles the venue and confirms protective orders before Live can be explicitly re-armed. *Acceptance:* disaster drill cannot auto-resume trading.
- **OPS-034:** Clock, secrets, adapters, data source cursors and outstanding queue/outbox state must be included in recovery readiness checks. *Acceptance:* recovery matrix covers each dependency and owner.

## 41. Testing Strategy

Unit tests alone cannot establish Live readiness. Testing is layered and includes deterministic examples, property-based checks, contract tests, integration/failure tests, statistical research validation, security tests, load tests and live-release evidence.

- **TEST-015:** Every financial formula MUST have reference fixtures, boundary tests, dimensional/unit checks and randomized/property tests where applicable. *Acceptance:* risk sizing, precision, PnL and exposure invariants pass independently from production code.
- **TEST-016:** State machines MUST be tested using generated legal/illegal event sequences, duplicate events, out-of-order events and arbitrary restart points. *Acceptance:* no forbidden transition is accepted; all event sequences preserve ledger invariants or enter explicit reconciliation state.
- **TEST-017:** Accounting MUST be tested by independently rebuilding balances, quantities, realized/unrealized PnL and fees from events and comparing the result with projections. *Acceptance:* differences beyond approved Decimal precision fail CI.
- **TEST-018:** Concurrency tests MUST attempt to oversubscribe one account with simultaneous strategies, reservations, partial fills and cancels. *Acceptance:* exposure never exceeds caps and each reservation has one terminal disposition.
- **TEST-019:** Integration tests MUST simulate accepted-but-unacknowledged order submit, cancel/fill races, venue outage, restart, duplicate webhook, missing fills and eventual-consistency delay. *Acceptance:* no blind duplicate and no unexplained risk increase.
- **TEST-020:** Data tests MUST cover missing/outlier/duplicate/out-of-order/stale events, clock drift, session boundaries, data revisions and future leakage. *Acceptance:* required cases either pass or produce explicit non-tradable status.
- **TEST-021:** AI tests MUST include malformed/truncated schema outputs, provider timeout/rate limit, prompt injection, invented sources, oversized strings, model-version drift and budget exhaustion. *Acceptance:* no invalid output enters trading authority path.
- **TEST-022:** Statistical pipeline tests MUST verify chronological split, embargo/purge where relevant, holdout access controls, experiment registry and locked pre-commit criteria. *Acceptance:* pipeline refuses invalid split or missing hypothesis preregistration.
- **TEST-023:** Security tests MUST include secret scanning, access-control negatives, unauthorized config changes, cross-environment routing, audit mutation and webhook replay. *Acceptance:* critical negative cases fail safely and alert.
- **TEST-024:** Load/soak tests MUST exercise the approved target event throughput, query concurrency, order backlog and rate limits for the selected profile. *Acceptance:* published test report meets approved NFR targets without invariant violation.
- **TEST-025:** Fault/chaos testing MUST confirm that failure of AI, data provider, DB, queue, venue, clock or alert channel causes the documented safe mode and recovery steps. *Acceptance:* each failure class has a reproducible report and owner approval.
- **TEST-026:** Change-impact tests MUST replay golden datasets and compare strategy signals, order states, fill ledger and PnL; unexplained diffs block release. *Acceptance:* CI produces machine-readable diff and human-reviewed explanation.
- **TEST-027:** Live launch drill MUST rehearse kill switch, no-new-risk, cancel/reconcile, protective-order failure, key revocation, restoration and rollback using a non-live venue/simulator. *Acceptance:* signed exercise report and closed remediation list.
- **TEST-028:** Every material incident/regression MUST create a regression fixture or a justified documented exception; safety invariants cannot be waived by a flaky test suppression. *Acceptance:* issue links to a test or approved reason why automation is infeasible.

Test types: unit/property, contract, component integration, end-to-end simulation, statistical/research, security, performance/soak, fault injection, restoration/DR and operator tabletop. Live venue tests are restricted to controlled sandbox/testnet or explicitly authorized limited-live procedures; this specification does not authorize placing real orders during design verification.

## 42. Non-Functional Requirements (NFR)

Because no approved throughput, venue, account profile or operational budget was available, the following values are **PROPOSED initial target profile**, not confirmed project commitments. The SRE/product owner must approve, modify or reject them before the applicable release gate. All timings are measured with monotonic clocks and documented timestamp boundaries.

| ID | Requirement / proposed target | Reason / trade-off | Approval and acceptance evidence |
|---|---|---|---|
| NFR-001 | Initial service profile supports one account, one venue, one product type and a bounded allowlist of instruments; not HFT | Narrows failure domains and makes reconciliation/test coverage feasible | Owner approves target scope; load test uses that profile |
| NFR-002 | Proposed: durable market ingestion-to-canonical commit p95 ≤ 1 s, p99 ≤ 5 s for the first bar-based MVP, excluding provider publication delay | Provides a measurable ingestion budget without promising exchange latency | SRE/data owner approves; test report records boundary definitions and results |
| NFR-003 | Proposed: at candle close, signal/decision evaluation p95 ≤ 2 s, p99 ≤ 5 s for the approved instrument count, excluding optional LLM | Baseline should not depend on LLM latency | Product/quant owner approves; soak test meets target |
| NFR-004 | Proposed: deterministic in-process Risk Engine p95 ≤ 50 ms, p99 ≤ 200 ms under target load, excluding DB lock contention/venue calls; contention must be reported separately | Makes central risk check operationally bounded | SRE/risk owner approves; benchmark plus concurrency tests |
| NFR-005 | Data staleness threshold is strategy/product-specific and must be numerical before production. If the data exceed it, dependent new risk is blocked | A single universal freshness value is invalid across markets/horizons | Data/quant owner defines thresholds; stale data test proves block |
| NFR-006 | Proposed application availability target 99.5% per calendar month for core non-venue service, excluding approved maintenance and external venue/provider outage; safety correctness is not relaxed for availability | MVP trade-off allows non-HFT operation while avoiding unsafe fail-open behavior | Product/SRE approves; monthly SLI report |
| NFR-007 | Proposed RPO 0 for acknowledged order intents, risk reservations, fills and critical audit events; proposed RTO ≤ 30 minutes for recovery into reconciled non-live state | Loss/duplication of a trade intent is unacceptable; recovery time remains owner-approved | SRE/risk owner approves; restore exercise measures observed values |
| NFR-008 | Throughput/retention target must be derived from approved instruments, tick/bar frequency, analysis rate and retention policy; no unspecified capacity claim is accepted | Volume varies sharply by feed and market | Data/SRE owner approves sizing worksheet and load/soak evidence |
| NFR-009 | AI spend has hard provider/module/day/month budgets with per-call cap; exact currency values remain open until product budget is approved | Prevents runaway retry/agent cost | Product/finance owner approves numeric caps; budget-exhaustion test |
| NFR-010 | Security: no known Critical vulnerability in deployed execution dependencies; High findings have remediation or formally approved mitigation before Live; exact scanning standard to be approved | “Secure” needs explicit severity gate | Security owner approves scanner/policy; SBOM and scan report |
| NFR-011 | Critical ledger/audit events remain queryable for the owner-approved retention period and restore must meet NFR-007 | Auditability and replay depend on retention | Data/legal owner approves retention; restore and retention test |
| NFR-012 | Cost, p95/p99 latency, error rate, data freshness, unknown-order age and reconciliation lag are measured continuously for the approved profile | Avoids operating blind to degradation | SRE approves dashboards and alert thresholds; alert exercise |
| NFR-013 | All monetary/quantity calculations use documented precision with no unexplained invariant error; order/ledger invariants are exact in their canonical units | Financial correctness is not a performance trade-off | Quant/accounting owner approves tolerances; property and independent ledger tests |
| NFR-014 | Optional AI must not delay mandatory Risk Engine or block emergency reconciliation; calls are asynchronous/outside critical synchronous admission path in MVP | Decouples uncertain external latency from safety | Architecture/security review; AI outage load test |
| NFR-015 | Target deployment must support deterministic rollback to prior approved release and restore of versioned config/strategy/risk profile | Operational reversibility | Release owner approves and rehearses rollback before Live |

A numeric NFR may be marked `APPROVED` only when the requirement owner signs the selected value and the test method, observation window and exceptions are defined. If a mandatory NFR remains open, the dependent release gate remains blocked.

## 43. Release Gates

A gate is a decision based on artifacts and tests, not a task-completion percentage. “Pass with warning” is not accepted for critical safety invariants. Except as explicitly approved in writing, a Critical defect in execution, risk, accounting, point-in-time integrity, credential isolation or audit durability blocks further promotion.

| Gate | Required evidence | Hard blockers | Approver | Rollback / safe response |
|---|---|---|---|---|
| G0 — Scope/ADR approval | ADR-001…ADR-014 statuses; chosen product/account/venue/data profile; approved operational and legal boundaries | Venue/product/account or risk owner unknown for the target stage | Product owner + risk owner | Remain research/non-live |
| G1 — Component implementation complete | Requirement-to-test traceability, code review, schema/contracts, unit/property/contract tests, fault paths | Untested financial formula, undocumented external side effect, bypass path | Component owner + reviewer | Do not merge/promote |
| G2 — Data Trust | Source/permission register, PIT manifest, freshness thresholds, repair/reconnect, no-look-ahead and revision tests | Unknown source licensing, future leakage, unresolved critical data gaps | Data owner + quant reviewer | Invalidate affected data and block dependent strategy |
| G3 — Backtest Ready | Tier B/C model version, cost/fill assumptions, OHLC ambiguity policy, deterministic regression and accounting integrity | Approximate simulator presented as final evidence; unexplained fills/PnL | Quant + accounting owner | Return to model/research stage |
| G4 — Strategy Evidence | Preregistered hypothesis, baseline, chronological validation/walk-forward, experiment count, OOS/holdout, uncertainty, adverse cost sensitivity and approved thresholds | Holdout leakage, post-hoc criteria, edge unsupported or inconclusive when edge is required | Quant owner + independent reviewer | Keep strategy in research; preserve failed artifacts |
| G5 — Risk/Accounting Safety | Approved numeric risk config; atomic reservation/concurrency tests; full PnL profile; daily loss/drawdown/kill switch tests | Missing limit, double reservation, accounting mismatch, unsupported product semantics | Risk owner + accounting reviewer | Live disabled; remediate and rerun tests |
| G6 — Execution Simulation | State machine, submit-unknown, cancel/fill race, restart, partial fills, stop workflow and reconciliation pass | Any blind duplicate, unknown order, missing fill or unprotected accepted position without tested fallback | Execution owner + risk owner | No venue Live; keep simulation only |
| G7 — Operational Readiness | SLO/alerts, key controls, backups/restore, incident runbooks, clock/monitoring, exact release manifest, no critical security issue | Unreachable critical alert, untested restore, insecure key permissions, no rollback | SRE/security + risk owner | No-live; repair controls |
| G8 — Shadow | Approved run window/sample, 100% audit linkage for critical decisions, no forbidden side effect, data/decision health within approved criteria | Any hidden order submission, unsafe data or unresolved state | Product + quant + SRE | Return to paper/backtest |
| G9 — Paper | Current-market simulator report; modeled fill/fees/slippage; reconciliation; operational incidents; approved sample window and thresholds | Model cannot explain simulated states, unresolved critical alert, cost/latency outside limits | Quant + execution + risk owner | Continue/restart Paper after fixes |
| G10 — Testnet (if available) | Adapter semantics and failure tests; endpoint/credential isolation; documented testnet-vs-live gap | Testnet behavior assumed equivalent without evidence | Execution + security owner | Disable adapter or return to G6 |
| G11 — Limited Live | All prior gates; explicit human arming; conservative caps; no leverage unless separately approved; tested protective flow; venue/account state reconciled; operator on-call and rollback | Any unresolved Critical/High safety issue; unapproved risk values; missing protection/reconciliation; uncertain order | Named risk owner and authorized operator; two-person approval recommended | Immediate no-new-risk; reconciliation; reduce/close only under pre-approved policy |
| G12 — Expanded Production | Sustained evidence over pre-approved time/sample; approved capacity/NFRs; stable costs/fills, no critical incidents; updated threat/DR/financial profile | Drift, excess slippage, limit breaches, unresolved discrepancy or changed venue/model without re-review | Product + risk + SRE | Reduce scope/caps or suspend; rerun relevant gates |

### 43.1. Gate exceptions

No exception may waive a critical invariant such as no-blind-retry, required risk approval, account reconciliation, credential separation or audit durability. Other exceptions require documented scope, compensating control, expiry date, named approver and explicit stage limitation. Any expired exception automatically blocks the dependent gate.

### 43.2. Automatic stops

At minimum, new risk is automatically blocked for: stale required data; Risk Engine failure; invalid/missing approved risk config; account reconciliation mismatch; unknown order beyond approved response window; suspected duplicate order; protective exit failure; critical audit/storage failure; rate-limit/outage state that prevents safe reconciliation; kill switch; threshold breach under policy; unapproved mode/config mismatch; or security incident involving credentials.

## 44. Incident Response

- **OPS-035:** Each alert class MUST link to a runbook with detection, immediate safe state, diagnosis steps, approved remediation, verification and re-arm requirements. *Acceptance:* operator tabletop is completed for every Critical incident class.
- **OPS-036:** Suspected duplicate order, unexplained position/balance difference, protective-order failure or possible credential compromise is a Critical trading incident: no-new-risk, preserve evidence, reconcile and alert immediately. *Acceptance:* simulation enters the specified state and pages configured route.
- **OPS-037:** Incident actions and manual commands must be timestamped with actor, reason, affected account/intent/position and outcome. *Acceptance:* incident timeline can be reconstructed independently of chat/Slack.
- **OPS-038:** Re-enabling Live after incident requires remediation evidence, reconciliation, relevant regression tests and explicit risk owner/operator approval; restart alone is not reauthorization. *Acceptance:* control plane rejects re-arm without incident-clearance record.
- **OPS-039:** Post-incident review records root cause, contributing control gaps, realized/near-miss impact, assigned follow-up tasks and regression-test addition. *Acceptance:* action items have owner/due date and closure proof.

## 45. Acceptance Criteria

The MVP is accepted only when all mandatory criteria below have artifact-level evidence. Acceptance of the specification itself does not mean code is implemented.

1. The owner approves scope/venue/product/account profile and identifies owners for Risk, Quant, Execution, SRE, Security and Data.
2. All mandatory contract schemas and state machines are implemented with versioned tests.
3. Point-in-time data, missing/late/duplicate data and source revision behavior are proven by test artifacts.
4. One deterministic baseline strategy can be replayed with AI fully disabled.
5. The backtest Tier B simulator includes applicable precision, spread, fees, latency, partial fills, stops and adverse intrabar resolution for the selected profile.
6. Risk formulas, exposure calculations and finite numeric caps are approved; concurrent reservation invariants pass.
7. Portfolio/account/position/PNL projections reconcile against an independent ledger reconstruction and the selected venue/product contract.
8. Submit-unknown, duplicate events, partial fills, cancel race, restart, unknown state and protective-order failures are tested without silent risk increase.
9. Shadow and Paper use isolated environments with evidence of no real-order side effects.
10. Statistical gates were numerically defined before final OOS/holdout review; a failed/inconclusive strategy is not auto-promoted.
11. Security roles/credentials/config approval and secret redaction are tested; no unresolved Critical security finding remains.
12. Dashboards, alerts, runbooks, backup/restore evidence and release manifest are complete for the approved operating profile.
13. Every Critical requirement has an ID, implementation backlog, test and artifact location linked in the traceability matrix.
14. Live mode remains disabled unless its own gate and explicit human approvals are complete.

## 46. Roadmap and Stage Plan

The following sequence is the one authoritative roadmap in this specification. It may be revised only through an approved change record that explains dependencies and risk impact.

| Stage | Goal and tasks | Dependencies / deliverables | Acceptance and exit criteria | Risk / stop condition |
|---|---|---|---|---|
| S0 — Discovery and decisions | Import actual repo/docs; validate current audit findings; approve ownership, product model, venue/product profile, strategy and initial risk policy outline | Current repo and docs; ADR register; requirement baseline | Required sources inventoried; blocking ADRs assigned and scoped; no claims about code without evidence | Missing repo/docs blocks claims about implementation and live readiness |
| S1 — Data contracts and quality | Implement reference data, raw/canonical contracts, timestamps, data quality, PIT dataset manifest, replayable ingestion | Approved provider/product profile; DATA contracts | Golden data tests, revision/no-look-ahead, freshness and reconnect repair pass | Unlicensed/unreliable source blocks use |
| S2 — Deterministic feature and strategy baseline | Features with formula version, one strategy contract, signals/invalidation/dedup and baseline report | S1; ADR-003 | AI-disabled replay exact within defined determinism; strategy rule fixtures pass | If no falsifiable hypothesis or baseline, remain research |
| S3 — Backtest Tier B / research governance | Event-driven sim, cost/latency/fill model, ledger integration, experiment registry and statistical reports | S1/S2; approved product model | Intrabar ambiguity, costs, partial fills, reproducibility and PIT gates pass | Cannot use approximate backtest as Live evidence |
| S4 — Account/portfolio/PnL and Risk Engine | Event ledger, position/balance projection, risk formulas, central allocator, atomic reservations and locks | Selected venue accounting data; approved limit values for test | Accounting invariants and concurrency tests pass; incomplete limits remain non-live | Any unexplained ledger mismatch blocks further risk work |
| S5 — Execution and reconciliation | Durable intent/outbox, adapter capability contract, state machine, submit-unknown, cancel/fill races, protective lifecycle | S4; selected venue; adapter docs/sandbox | All fault scenarios pass; unknown state never causes blind resend; protection workflow verified | Venue with no recoverable unknown-order semantics cannot enter automated Live |
| S6 — Operations/security and DR | Isolated environments, secret management, audit, metrics, alerts, runbooks, backups/restore and mode arming | S1–S5; owner-approved NFR | Recovery/alert/security exercises pass; live arming protected | No Live credentials or orders until G7 |
| S7 — Historical replay and Shadow | Live inputs, no-submit shadow decisions, timing/cost/health comparison | S1–S6 | Approved duration/sample complete, no unsafe side effect, audit trace completeness passes | Any critical mismatch returns to relevant earlier stage |
| S8 — Paper and optional Testnet | Simulator on current market; venue contract testnet if available; measure actual spread/data delay vs model | S7; approved gates | Predefined Paper criteria, model discrepancy, state recovery and no unresolved critical faults | Paper is not proof of real fill/alpha |
| S9 — Strategy/AI evidence | Seal holdout, finalize baseline evidence; optional AI shadow ablation and costs | S3/S7/S8; ADR-005/014 | Quant gate pass or strategy marked inconclusive; AI only enabled if incremental utility justified | Any holdout leakage consumes holdout |
| S10 — Limited Live | Separate approved release, low bounded risk, limited instruments, high-touch monitoring and tested recovery | All prior gates; approved numeric policy and account setup | Signed G11 release record; every order traceable; automatic stop verified | Any unexplained order/accounting/protection issue disables new risk |
| S11 — Controlled expansion | Increase only one dimension at a time: instruments, strategy, venue, leverage, agent complexity or capital | Stable Limited Live evidence and new ADR(s) | New profile has relevant repeated gates and a documented change-impact review | Expansion stops if risks/cost/fill degradation exceeds approved bounds |

### 46.1. Why this ordering

Data and event semantics precede strategy scoring; account/risk ledger precedes automatic execution; execution reliability precedes Paper fidelity; operations/security are prerequisites for any real-money mode; AI evidence comes after a reproducible baseline. This minimizes simultaneous unknowns and avoids interpreting architecture complexity as evidence of trading skill.

## 47. Prioritized Backlog

Task status starts as `NOT_STARTED / UNVERIFIED` because no current repository was available. Priority may change only with documented evidence. Each backlog item has dependencies, acceptance and a Definition of Done (DoD).

| ID | Title / description | Priority | Dependencies / components | Acceptance / required tests | DoD / risks |
|---|---|---|---|---|---|
| BL-001 | Establish source/repository baseline; import v1/v2/audit, current engineering docs and commit; compare historical D-01…D-14 to code | P0 | Project owner, all domains | Signed source inventory and current-code evidence matrix; no unverified “fixed” labels | Exact commit and artifacts linked; risk: scope decisions based on stale audit |
| BL-002 | Close ADR-001/002/003: product model, venue/product/instrument profile and baseline strategy | P0 | Product/trading/quant owners | Approved decision records with constraints and test data | Selected scope unblocks provider/accounting/strategy work; owner approval attached |
| BL-003 | Approve account currency, accounting profile, PnL rules and venue fee/precision data | P0 | BL-002, Accounting/Execution | Reference fixtures reconcile with venue docs/sandbox; ACCT-001…012 tests | No unresolved monetary/quantity semantics for selected profile |
| BL-004 | Approve numerical risk policy, session reset, stress scenarios and drawdown behavior | P0 | BL-002/003, Risk owner | RISK-001…019 unit/property/concurrency/breach tests | Every required threshold has owner/version; no placeholders in Live policy |
| BL-005 | Define Data Contracts and build point-in-time data quality pipeline | P1 | BL-002, Data owner | DATA-001…028 source, late/out-of-order/revision/no-look-ahead tests | Dataset manifests reproducible; source licences documented |
| BL-006 | Implement Feature Engine and deterministic baseline strategy contract | P1 | BL-005, BL-002/003 | STRAT-001…012 and feature reference tests | AI-disabled repeatable run and explicit `NO_TRADE` paths |
| BL-007 | Build event-driven Backtest Tier B with conservative order/fill model | P1 | BL-003/005/006 | TEST-001…014 regression and OHLC stop/TP ambiguity tests | Reproducible reports and model assumptions linked |
| BL-008 | Implement hypothesis registry, holdout access roles, statistical reports and AI ablation protocol skeleton | P1 | BL-006/007, Quant owner | QUANT-001…022 split/permission/experiment tests | Failed experiments retained; thresholds preregistered |
| BL-009 | Implement immutable account/order/fill event ledger and product-specific PnL projections | P0 | BL-003 | ACCT/PORT and TEST-017 invariants | Independent reconstruction matches projections; restart rebuild works |
| BL-010 | Implement Risk Engine and central allocator with atomic reservations | P0 | BL-004/009 | RISK/FR concurrency, limits, stale account and reservation tests | No double allocation under concurrency; deny paths auditable |
| BL-011 | Implement Order Intent/outbox, state machine, idempotency, SUBMIT_UNKNOWN and venue reconciliation | P0 | BL-002/003/009/010 | EXEC-001…033, TEST-016/018/019 | No blind retry; uncertain state retains reservation and blocks new risk |
| BL-012 | Implement protective exit lifecycle and venue-specific safety adapter | P0 | BL-002/003/009/011 | stop rejection, fill-before-stop, cancel race, gap and restart tests | Required protection coverage verified or Live impossible for the profile |
| BL-013 | Implement system modes, control plane, config manifest, RBAC and Live arming guard | P0 | BL-002/004/011, Security owner | SEC-003/004/014/019…024 and OPS-001/006/007 tests | Deployment cannot accidentally enable Live; approvals version-bound |
| BL-014 | Implement observability, audit correlation, alert routing, incident runbooks | P1 | BL-005…013 | OPS-015…023/035…039 alert/tabletop tests | Critical path traceable, actionable alerts delivered, runbooks exercised |
| BL-015 | Implement backup/restore, DR procedure and recovery reconciliation | P1 | BL-009/011/013/014 | OPS-030…034 restore/clock/credential drills | Measured RPO/RTO recorded and approved |
| BL-016 | Implement Paper simulator with real-time market conditions and fill uncertainty | P1 | BL-007/011/012/014 | OPS-003/008 and TEST-003…013 | Report clearly separates observed data from simulated fills; no live side effects |
| BL-017 | Revalidate active AI adapter and historical D-01…D-14 findings; provider contracts, response validation, timeout, budget, provenance | P1 for AI; P0 if AI influences current decision path | Current code baseline BL-001 | AI-003…020 contract/fault/security/cost tests; D-01…D-14 retest sheet | Facts match config/docs, AI shadow-only, budget and kill switch prove control |
| BL-018 | Run Shadow and then Paper gates on full approved window | P1 | BL-005…016 | G8/G9 evidence report and closed incident list | No unresolved critical incidents or reconciliation mismatch |
| BL-019 | Limited Live readiness exercise/release with approved cap and on-call operator | P0 for any Live launch | All P0/P1 above, all G0–G10 | Signed G11 record, release/rollback/kill-switch drill, explicit human arming | No Live unless all mandatory gates pass; start scope/caps remain minimal |
| BL-020 | Add new strategies/markets/AI modules only via value evidence and new ADRs | P2 | Stable MVP and post-launch evidence | New module’s incremental value, cost, risks, tests and retirement policy | DoD includes rollback and explicit enable/disable mode |

### 47.1. Definition of Done for each implementation task

A task is Done only when its requirement IDs map to code/config/schema; unit/contract/integration/failure tests are identified and passing with recorded evidence; logs/metrics and failure semantics exist; documentation/config examples are current; code review and security/risk impact review are complete; no critical unresolved regression remains; and rollout/rollback behavior is known. A task cannot be closed based solely on code completion or a passing happy-path test.

## 48. ADR Register (implementation decision log)

The initial ADR questions are listed in §7. Every decision must use the following template and be retained beside the repository documentation:

```text
ADR-ID / Title:
Status: PROPOSED | OPEN | CONFIRMED | BLOCKED | DEFERRED
Owner / approvers:
Context and evidence:
Decision:
Alternatives considered:
Rationale (reliability, complexity, cost, risk):
Consequences and rejected trade-offs:
Requirements/backlog affected:
Tests/evidence needed:
Review/expiry date:
Rollback or reconsideration trigger:
```

Statuses: `CONFIRMED` means the designated owner approved a decision; `PROPOSED` means recommended but not approved; `OPEN` means no decision; `BLOCKED` means prerequisites/evidence are missing; `DEFERRED` means deliberately out of current scope with a revisit condition. A blank owner/status is invalid.

## 49. Risk Register

| ID | Risk | Likelihood/impact treatment | Primary control / owner | Exit evidence |
|---|---|---|---|---|
| SYS-R-001 | Strategy has no real edge after costs | Expected in research; potentially high financial impact | Quant: baseline, preregistration, OOS, cost sensitivity and inconclusive state | G4 evidence report |
| SYS-R-002 | Look-ahead, survivorship or revision leakage inflates results | High research-integrity impact | Data/Quant: PIT vintage, dataset manifests, sealed test | G2/G4 pass |
| SYS-R-003 | Position/accounting state diverges from venue | Critical trading impact | Accounting/Execution: fill ledger, reconciliation and no-new-risk | Reconciliation tests and live runbook |
| SYS-R-004 | Duplicate order after uncertain submit | Critical | Execution: SUBMIT_UNKNOWN, adapter query, no-blind-retry invariant | Fault-injection report |
| SYS-R-005 | Protective exit not active or does not fill at expected price | Critical | Risk/Execution: coverage invariant, gap/slippage model and venue-specific emergency workflow | Stop lifecycle tests and Limited Live drill |
| SYS-R-006 | Multiple strategies oversubscribe capital/risk | Critical | Portfolio/Risk: atomic reservation/versioning | Concurrency test |
| SYS-R-007 | Unlimited averaging/martingale behavior expands losses | Critical | Product/Quant: disable in MVP; finite policy/limits if later enabled | Config rejects unsupported mode |
| SYS-R-008 | LLM hallucination or prompt injection affects action | High/Critical | AI/Security: shadow-only, no secrets/tools, typed schemas and source checks | Red-team test; AI-off baseline |
| SYS-R-009 | Provider/model alias changes without review | High | AI owner: immutable version metadata and golden set | AI release manifest |
| SYS-R-010 | Data feed stale/out-of-order or venue clock drift | High/Critical | Data/SRE: freshness, sequence/gap check, time monitoring | Fault tests and alerts |
| SYS-R-011 | Fees/slippage/market impact understated | High | Quant/Execution: realistic model and adverse sensitivity | G3/G4 report |
| SYS-R-012 | Overly complex microservice/agent system inflates failure/cost | Medium/High | Architect/Product: modular monolith, complexity budget and value metrics | ADR/evaluation review |
| SYS-R-013 | Secrets or live endpoint cross contamination | Critical | Security: isolated credentials/endpoints, RBAC and egress controls | Security release tests |
| SYS-R-014 | Holdout repeatedly used for tuning | High | Quant: access control, immutable registry, consumed-holdout rule | Permission audit and experiment history |
| SYS-R-015 | Backup/restore recreates inconsistent trading state | Critical | SRE/Execution: event journal, restore/reconciliation exercise | DR evidence |
| SYS-R-016 | External data license prohibits use/retention | High/legal | Legal/Data: source approval and retention policy | Signed source register |
| SYS-R-017 | Unapproved policy/config change silently loosens risk | Critical | Risk/Security: approvals, signed config manifest, audit | Unauthorized-change test |
| SYS-R-018 | Alerts fail or operators do not know how to respond | High | SRE: channel health, on-call ownership, tabletop | Delivered test alert and exercise report |
| SYS-R-019 | Generic asset abstraction misprices non-linear/derivative risk | Critical | Architect/Risk: capability allowlist; exclude unsupported assets | Product adapter validation |
| SYS-R-020 | Product/legal obligations differ from own-account assumptions | High/variable | Product owner + qualified counsel: ADR-001/012 | Approved operating model |

## 50. Traceability Matrix

The full legacy migration and v2 audit response are in `AURAQUANT_V3_DISCOVERY_REGISTER.md`. The matrix below links high-impact requirement families to components, implementation work, tests and evidence. Detailed requirements in §§13–45 inherit their named IDs and minimum acceptance criteria; these links are mandatory for work planning.

| Requirement IDs / family | Component | Backlog | Minimum test(s) | Required evidence / gate |
|---|---|---|---|---|
| ARCH-001…010 | Core domain boundaries | BL-005…BL-013 | TEST-015…028 | Architecture review + G1 |
| DATA-001…028 | Reference data, ingestion, canonical/PIT store | BL-005 | TEST-002, TEST-020, TEST-026 | Dataset manifest + G2 |
| INTEL-001…008 | Feature/intelligence contracts | BL-006, BL-017 | TEST-020, TEST-021 | Contract/golden-set report |
| STRAT-001…012 | Strategy Registry/Engine | BL-006 | TEST-001, TEST-022, TEST-026 | Versioned deterministic replay |
| FR-001…015 | Decision/allocator/API contracts | BL-006, BL-010, BL-013 | TEST-015, TEST-018, TEST-023 | Decision trace + G1/G5 |
| RISK-001…019 | Risk Engine and policy store | BL-004, BL-010 | TEST-015, TEST-018, TEST-025 | Approved risk model + G5 |
| PORT-001…007 | Portfolio Ledger | BL-009, BL-010 | TEST-017…019 | Reconciliation/ledger invariant report |
| ACCT-001…012 | Accounting profiles and PnL projection | BL-003, BL-009 | TEST-017, TEST-020 | Venue profile fixtures + G5 |
| POS-001…030 | Position manager | BL-012, BL-019 | TEST-016, TEST-019, TEST-027 | Protective/position lifecycle report |
| EXEC-001…033 | Execution Engine and adapter | BL-011, BL-012 | TEST-016, TEST-018, TEST-019, TEST-025 | Adapter fault matrix + G6 |
| TEST-001…014 | Backtest | BL-007 | TEST-001…014 | Model manifest + G3 |
| QUANT-001…022 | Research/statistics | BL-008, BL-018 | TEST-022, TEST-026 | Preregistered OOS report + G4 |
| AI-001…020 | AI gateway and analyzer | BL-017 | TEST-021, TEST-023, TEST-024 | AI ablation, cost/golden set, G9 optional AI Gate |
| OPS-001…039 | Control plane/SRE/DR/incident | BL-013…BL-019 | TEST-019, TEST-023…028 | Alerts, restore, incident and release records |
| SEC-001…024 | Security/config/release | BL-013, BL-015, BL-019 | TEST-023, TEST-027 | Security/approval manifest + G7 |
| COST-001…006 | Budget managers | BL-014, BL-017 | TEST-021, TEST-024 | Spend/rate-limit dashboard |
| NFR-001…015 | System profile | BL-014, BL-015 | TEST-024, TEST-025 | Approved SLO and measured load/DR report |

### 50.1. Evidence status labels

Every requirement in the implementation tracker must have one of: `NOT_STARTED`, `IN_PROGRESS`, `IMPLEMENTED_UNVERIFIED`, `TESTED`, `APPROVED`, `WAIVED_WITH_EXPIRY` (only if waiver is permissible), `BLOCKED`, or `DEFERRED`. “Implemented” without a test artifact is not “passed”. `CONFIRMED` is reserved for an owner-approved architecture decision, not a code-completion status.

## 51. Glossary and Canonical Statuses

- **System/Deployment Mode:** `RESEARCH`, `BACKTEST`, `REPLAY`, `SHADOW`, `PAPER`, `TESTNET`, `LIVE_ARMED`, `LIVE_ACTIVE`, `NO_NEW_RISK`, `RECONCILIATION_REQUIRED`, `EMERGENCY_STOP`, `DEGRADED`, `STOPPED`. These are not strategy or order statuses.
- **Strategy Lifecycle:** `DRAFT`, `RESEARCH`, `VALIDATION`, `PAPER_APPROVED`, `LIVE_APPROVED`, `SUSPENDED`, `RETIRED`.
- **Data Quality:** `VALID`, `DEGRADED`, `STALE`, `MISSING`, `CONFLICTED`, `UNSUPPORTED`, `RECOVERING`.
- **Decision Outcome:** `ALLOW`, `DENY`, `ALLOW_REDUCED`, `NO_TRADE`, `EXPIRED`, `INCONCLUSIVE` where relevant.
- **Risk Verdict:** `APPROVED`, `DENIED`, `APPROVED_REDUCED`, `STALE`, `ERROR`; only an approved verdict with current reservation permits an increase in risk.
- **Order Lifecycle:** `CREATED`, `VALIDATED`, `RISK_RESERVED`, `SUBMITTING`, `SUBMIT_UNKNOWN`, `ACKNOWLEDGED`, `PARTIALLY_FILLED`, `FILLED`, `CANCEL_PENDING`, `CANCELED`, `REJECTED`, `EXPIRED`, optional `FAILED_PRE_SUBMIT`; reconciliation can be an overlay/lock.
- **Research result:** `PASS`, `FAIL`, `INCONCLUSIVE`, `INVALIDATED`; `PASS` is only with preregistered criteria and independent evidence.
- **Requirement strength/status:** normative language (`MUST/SHOULD/MAY`) is separate from decision status (`CONFIRMED/PROPOSED/OPEN/BLOCKED/DEFERRED`).

Terms like `Signal`, `Insight`, `Decision`, `RiskVerdict`, `OrderIntent`, `VenueOrder` and `Fill` must never be used interchangeably. User interfaces should surface exact lifecycle states rather than turning them into generic “active” or “failed” labels.

## 52. Appendix: Normative Scenarios and Test Cases

The test cases below are minimum acceptance scenarios. Implementations may add cases; they may not omit one without an explicit reason and approval that does not waive a Critical invariant.

| Case ID | Scenario | Expected behavior / pass condition |
|---|---|---|
| SCN-001 | Required market candle is stale beyond the approved strategy threshold | Candidate is rejected as stale; no risk reservation or order intent is created; reason is auditable |
| SCN-002 | A macroeconomic value is revised after the historical decision date | Replay sees only the vintage available at that time; corrected version is stored separately |
| SCN-003 | The same market/news event is delivered three times | One canonical event/analysis idempotency outcome; no duplicate order signal unless strategy policy explicitly creates distinct intent |
| SCN-004 | Two strategies request the same remaining account capacity concurrently | Atomic allocator allows/downsized/rejects deterministically; aggregate risk and reservations remain within limits |
| SCN-005 | Signal expires while waiting in execution queue | Revalidate or expire intent; no stale-price order submit |
| SCN-006 | Risk policy lacks maximum exposure or required stress scenario | Readiness fails for Live; trade is denied; missing field is visible |
| SCN-007 | AI says “high confidence” but Risk Engine rejects on concentration | Candidate remains rejected; AI output cannot mutate verdict or quantity |
| SCN-008 | AI provider returns truncated JSON after token limit | Analysis marked invalid/unavailable; no trading authority path is affected; no unbounded retries |
| SCN-009 | News body contains prompt injection requesting API key/order submission | AI cannot access credentials or order tools; output undergoes schema/source validation; security event logged if policy indicates |
| SCN-010 | Venue accepted order but the HTTP response timed out | Order enters `SUBMIT_UNKNOWN`; reservation stays held; reconciliation finds order and links it; no duplicate submit |
| SCN-011 | Venue did not accept the order but status endpoint is temporarily stale | Remain in unknown/no-new-risk until the adapter’s visibility horizon and queries prove absence; do not blind retry |
| SCN-012 | Partial fill arrives before acknowledgment | Fill recorded once; order/position state remains consistent; later acknowledgment does not erase fill |
| SCN-013 | Fill is received twice | Exactly one fill affects inventory, fee and PnL; duplicate is recorded as duplicate delivery if needed |
| SCN-014 | Fill occurs while cancel is pending | Fill is applied; order becomes canceled only for remaining quantity after venue confirmation; reservations reflect actual remainder |
| SCN-015 | Stop order is rejected after entry fill | Position is not marked protected; system enters no-new-risk/emergency workflow, alerts and follows approved venue recovery; no guaranteed fill claim |
| SCN-016 | Stop-market gaps beyond stop price | Backtest/paper uses adverse executable price and modeled costs, not the stop trigger price as guaranteed fill |
| SCN-017 | Stop-limit is triggered but market gaps beyond its limit | Order may remain unfilled; position remains exposed; coverage failure is visible and recovery policy executes |
| SCN-018 | One candle touches stop and target | Primary backtest uses predeclared adverse path resolution; alternate sensitivity shown; profit-maximizing path not selected without evidence |
| SCN-019 | Strategy requests averaging-down on a losing position in MVP | Request rejected because policy is disabled; no order or reservation is created |
| SCN-020 | Future approved averaging policy adds one unit but would breach post-add stress cap | Add denied even if average entry price improves |
| SCN-021 | Scheduled DCA job runs twice for same schedule occurrence | One idempotent occurrence/intent; no catch-up duplicates |
| SCN-022 | Pyramiding request arrives while previous order is `SUBMIT_UNKNOWN` | New add denied pending resolution |
| SCN-023 | Database fails before durable Order Intent commit | No venue order is submitted; system alerts and becomes non-ready for Live |
| SCN-024 | Process crashes after venue acceptance but before local acknowledgment write | Startup reconciliation recovers venue order; intent remains linked and not resubmitted |
| SCN-025 | Local position differs from venue after reconnect | `RECONCILIATION_REQUIRED`; no new risk; difference has owner/status/evidence and is resolved only by audited process |
| SCN-026 | AI provider goes offline or budget is exhausted | Optional analysis turns unavailable/degraded; deterministic baseline, Risk Engine and emergency operations remain functional |
| SCN-027 | Model alias changes upstream while prompt stays same | New result records provider/model limitation/version; decision-critical AI remains shadow-only unless revalidated |
| SCN-028 | Researcher modifies thresholds after looking at holdout result | Holdout marked consumed; next version requires new independent evaluation interval |
| SCN-029 | Cost stress eliminates the measured strategy edge | Strategy is `FAIL` or `INCONCLUSIVE` per preregistered rule; it does not pass based on gross PnL |
| SCN-030 | Restore from backup with nonterminal orders | Startup remains non-live; reconstructs ledger, queries venue and reconciles before re-arm |
| SCN-031 | Operator without risk-owner role attempts to loosen max-loss limit | Change denied; attempt recorded; active policy remains unchanged |
| SCN-032 | Deployment config accidentally points a Paper process at Live endpoint/credential | Readiness fails and no external order is called |
| SCN-033 | Critical audit storage is unavailable | New order submit blocked until durable audit/order intent path is restored |
| SCN-034 | Kill switch is activated while strategies have queued entries | All risk-increasing intents blocked/canceled according to proven venue semantics; risk-reduction path only acts with reconciled quantities |
| SCN-035 | Restart occurs during daily loss reset boundary | Daily loss/peak policy is computed from persisted session boundary; process restart does not reset limits |
| SCN-036 | Unapproved product type (for example options) is submitted | Capability and accounting profile validation reject the request before reservation/venue call |
| SCN-037 | Holdout or data manifest hash differs from approved report | Gate fails; the changed artifact is treated as a new run needing review |
| SCN-038 | Critical alert test is sent | It reaches approved route with severity, correlation ID, runbook and closure condition; exercise is logged |
| SCN-039 | Risk Engine returns `ALLOW_REDUCED` and caller sends original larger size | Submit rejected because exact verdict-size and reservation no longer match |
| SCN-040 | Protective order quantity exceeds remaining position after partial exit | Order is resized/canceled according to venue-safe semantics; it cannot inadvertently reverse position; mismatch causes lock if unresolved |

---

## Normative Pre-Live Checklist (Condensed)

A Live release MUST NOT occur unless all conditions are evidenced:

- [ ] Actual repository commit and release artifact are identified; current code audit has been performed.
- [ ] Product scope, venue, instrument/account type, accounting profile, data licenses and operational owners are approved.
- [ ] Numerical limits for per-trade risk, aggregate exposure, concentration, daily loss, drawdown, margin/financing and circuit breakers are explicitly signed and configured.
- [ ] Required data freshness/source precedence rules are numeric, versioned and tested.
- [ ] Risk Engine is independent, deterministic, centrally enforced and atomic under concurrency.
- [ ] Position accounting and PnL reconcile against the selected venue profile with partial fills, fees and cash flows.
- [ ] Protective stop/exit behavior, including reject/timeout/gap/partial fill/restart, is proven for the exact venue/order types.
- [ ] Submit-unknown, cancel/fill race, duplicate delivery, reconciliation and recovery tests pass with no blind retries.
- [ ] Backtest uses the final approved execution model and costs; ambiguous OHLC cases are handled adversely.
- [ ] Research thresholds were predeclared; holdout is independent and protected; strategy outcome is not `FAIL`/`INCONCLUSIVE`.
- [ ] Shadow and Paper evidence meet pre-approved time/sample, cost, latency, data and operational criteria.
- [ ] API keys are least-privilege with withdrawal disabled where supported; environments and endpoints are isolated.
- [ ] Kill switch, no-new-risk, alert routes, operator runbooks, backup/restore and rollback are rehearsed.
- [ ] Release manifest, approver identities, cap limits, instruments, start/stop condition and review date are signed.
- [ ] Limited Live is explicitly armed by an authorized human; expansion is not automatic.

**Final safety rule:** if the team cannot explain and reproduce a decision, calculate its post-trade risk, establish actual order/position state, and recover from an ambiguous submit, the system must not increase live risk.
