# AuraQuant v3.0 — Independent Review and Readiness Report

**Review date:** 2026-10-24  
**Review scope:** specification review and migration of available source documents.  
**Status:** `PROPOSED — ready for owner review; blocked for Live until explicit decisions and implementation evidence are available`  

**Branding:** Project name updated to AuraQuant. Legacy v1/v2 filenames are retained only to identify the reviewed source artifacts.
**Companion:** `AURAQUANT_V3_DISCOVERY_REGISTER.md` holds the detailed source inventory, migration map, contradiction register and 28-finding closure matrix.

## 1. Executive Verdict

**The v3 specification is materially more actionable than v2, but it is not a declaration that the existing implementation is ready or safe for Live.** It is a normative target document with deterministic financial/risk contracts, a more complete order lifecycle, an accounting/profile boundary, event-driven backtest requirements, research governance, operational gates and traceability.

**Specification readiness score: 84/100.** This score applies to the completeness and testability of the *document*, not to code, strategy profitability, deployment or current operational readiness. No code-readiness score is claimed because the current repository was not present in the workspace. Live readiness is **BLOCKED** until the current repository has been audited and the venue, product/account profile, approved numeric risk limits, protective-order behavior, quantitative thresholds, source rights and operational targets are explicitly approved and tested.

The v3 review is based on the actual files available here: `AuraTrade_TZ_v1.md`, `AuraTrade_TZ_v2.md`, and `AuraTrade_Audit_TZ_v2.md`. The search of common workspace roots did not find a current project checkout or separate engineering documents. This is a scope limitation, not evidence that those materials do not exist elsewhere.

## 2. Sources Actually Inspected

| Source | Findings and how it was used | Limitation |
|---|---|---|
| `AuraTrade_TZ_v1.md` | Found and reviewed; baseline design, data, intelligence, strategy, averaging, risk, execution, backtest, security and roadmap themes migrated | No repository-level source linkage/commit proven |
| `AuraTrade_TZ_v2.md` | Found and reviewed, including all of Part II, D-01…D-14 historical code-audit material, ADR list and proposed MVP | The document describes a specific past audit snapshot and cannot prove current code state |
| `AuraTrade_Audit_TZ_v2.md` | Found and reviewed; its 28 findings, scoring, blockers and priorities were mapped to the new specification | It audits the document v2, not a fresh code checkout |
| Current code, test suite, CI, runtime configuration | Not found in current workspace; not analyzed or executed | Cannot claim any implementation is complete or any test passes |
| Standalone ADRs, engineering principles, current roadmap/backlog, Risk Engine/execution specifications, AI provider docs, runbooks | Not found in searched workspace roots | The current authoritative versions may exist elsewhere; owner should provide them before implementation baseline is frozen |

The detailed file paths, observed word/line counts and evidence boundary are documented in `AURAQUANT_V3_DISCOVERY_REGISTER.md`.

## 3. Ten Principal Architecture Decisions in v3

1. **Modular monolith first.** Preserve domain boundaries and testability, but do not deploy a microservice per logical analyst/agent. Split only for measured scaling, availability or credential isolation reasons.
2. **Single authoritative risk/portfolio ledger.** Strategies may generate candidates in parallel, but admission and reservation are atomic across the account to prevent double allocation.
3. **No risk-increasing execution without a durable chain.** Candidate → validation → Risk Verdict → reservation → durable Order Intent → execution; the exact approved size and policy version are bound to the intent.
4. **No blind order retry.** Uncertain submit enters `SUBMIT_UNKNOWN`, holds a conservative reservation and requires venue-specific reconciliation before a resend decision.
5. **Order states, operational lock and system modes are separated.** `RECONCILIATION_REQUIRED` is an overlay/lock, strategy lifecycle does not arm Live, and restart is not live authorization.
6. **Venue/product capability profiles are mandatory.** Instrument precision, accounting, stop semantics, cancellation/replace, client IDs, event visibility and margin rules cannot be assumed uniform.
7. **Protective exits are an end-to-end lifecycle.** The document defines protection coverage, stop-market vs stop-limit risk, rejection/timeout/partial-fill/restart cases and a release blocker if the venue path is not proven.
8. **Initial Live scope excludes complexity that magnifies risk.** The proposed MVP uses one approved venue/profile and baseline strategy; leverage/shorts, averaging-down, scheduled DCA, pyramiding and unsupported nonlinear products are disabled initially.
9. **Quant validation is a controlled research process.** Hypothesis registry, independent holdout, walk-forward, costs, multiple-testing controls, uncertainty and inconclusive outcomes are required; thresholds must be preregistered and owner-approved.
10. **AI is optional and untrusted.** AI starts shadow-only, has no venue credentials/order tools, strict structured-output and source checks, bounded costs/retries, auditable versioning, and no effect on eligibility/size until incremental benefit is proven.

## 4. Audit v2 Findings: Closure Status

The previous document audit listed 28 findings (4 Critical, 15 High, 8 Medium, 1 Low). All are mapped individually in the Discovery Register, §5. “Closed in spec” means an explicit v3 specification addresses the issue; it does not mean implementation or test evidence already exists.

| Severity | Count | Closed by the specification | Still operationally blocked / owner decision required |
|---|---:|---|---|
| Critical | 4 | Scope ambiguity handled through explicit MVP profile and blocking ADRs; risk formula family and fail-closed semantics added; protective lifecycle and release gates defined | Venue/product/account profile, actual approved numeric risk limits and venue-specific protective semantics must be selected and validated |
| High | 15 | Intrabar ambiguity, lifecycle transition behavior, allocator, product-specific accounting, stress/concentration model, AI governance, claim provenance, temporal semantics, cost sensitivity, holdout controls, AI versioning, NFR profile, product allowlist, AI ablation and release configuration are addressed | Some gates remain conditional on numeric cost/stale-data/NFR values, venue semantics, current repository implementation and approved holdout ownership |
| Medium | 8 | Roadmap duplication, stage sequencing, lifecycle naming, property/fuzz/accounting tests, strategy scope and data precedence were made explicit | Legal/licensing, NFR values, alert channels and a subset of deployment controls require owner/external review and implementation evidence |
| Low | 1 | Glossary and state names are normalized | Must be maintained during implementation |

### Historical D-01…D-14 items

The v2 text contains a prior repository audit list covering provider/model truthfulness, active adapter tests, truncated outputs, retry/fallback, budget/rate limits, data freshness, statement length/source grounding, safe rendering, provenance, timeout configuration, correlation IDs, startup checks, prompt versioning and analysis deduplication. In v3 these are **pending current-commit revalidation tasks**, not declared current defects and not declared fixed. Backlog BL-001 and BL-017 require comparison against the actual current source and tests.

## 5. Remaining Critical Blockers

These are gates, not hidden assumptions. Each must be resolved before the relevant build or Live stage:

| Blocker | Why it blocks | Required owner/evidence |
|---|---|---|
| **C-01 — Current repo and authoritative documents unavailable in this workspace** | The v3 requirements cannot yet be mapped to actual modules, migrations, configs or tests; old code-audit claims may be stale | Provide current checkout/branch/commit and authoritative engineering docs; complete BL-001 with a requirement-to-code/test evidence matrix |
| **C-02 — Numerical Risk Policy not approved** | Formulas alone do not define acceptable risk appetite; without explicit cap values and reset rules the engine must deny Live | Named Risk Owner approves per-trade, account, portfolio, exposure, concentration, daily loss, drawdown, cost/liquidity and circuit-breaker configuration; BL-004 |
| **C-03 — First venue/account/product profile not selected** | Order types, accounting, order visibility, client-ID uniqueness, fees, precision, margin and stop semantics are venue/product-specific | Approve ADR-002/007/009 and provide venue docs/sandbox evidence, adapter capability matrix and accounting profile; BL-002/003/011/012 |
| **C-04 — Protective exit and unknown-order recovery not proven against selected venue** | Position protection cannot be guaranteed by a generic diagram; wrong recovery can create a duplicate or leave residual exposure open | Pass submit-unknown, partial-fill, cancel race, rejected stop, restart and reconciliation tests for the exact adapter; G6 |
| **C-05 — Strategy release thresholds and holdout process not approved** | No strategy can be classified as supported if its success criteria are chosen after seeing results | Quant owner fixes baseline, costs, test windows, uncertainty and risk thresholds before holdout; holdout custodian/access controls; BL-008 |
| **C-06 — Operational and legal profile not approved** | Retention, data use, user model, availability and incident response vary by business model/jurisdiction | Product/SRE/security/legal owners approve ADR-001/006/010/012 and NFR profile before affected production mode |

## 6. Remaining High-Priority Decisions / Risks

- **High:** freshness, source precedence and tolerated provider divergence thresholds need per-data-class values and owner sign-off.
- **High:** fee/spread/slippage/latency/impact assumptions need a venue/product execution profile and stress ranges.
- **High:** accounting base currency, mark source, FX conversion and product-specific realized/unrealized PnL policy need approval.
- **High:** SLO, throughput, data retention, AI spend caps, alert routing and RPO/RTO values are proposed until approved.
- **High:** current active AI provider/model/timeout/budget/truncation and audit behavior must be revalidated on the actual current commit if AI exists in the implementation path.
- **High:** data-provider legal/licence terms and whether the project is own-account only or multi-tenant SaaS are still open.
- **High:** correlated/factor stress modelling is not represented as fully solved by one generic formula; MVP uses strict concentration/stress caps, with validated covariance/factor models required before broader multi-asset claims.

The v3 file lists unknowns as `OPEN`, `PROPOSED`, `BLOCKED` or `DEFERRED` rather than filling them with fabricated approved values.

## 7. Requirements Changed or Narrowed

- Multiple-market target remains a long-term architecture goal, but initial execution is a single selected venue/product profile.
- Multi-agent AI is not an MVP dependency. Deterministic features, baseline strategy, risk and execution must function with AI off.
- Averaging-down, schedule-based DCA and pyramiding are separate policies and disabled in the initial Live profile. Each requires a new decision, finite caps and full aggregate risk tests.
- Generalized asset support is replaced by a capability allowlist. A product is not Live-capable until its data, order, protection, precision, accounting and margin semantics are implemented and tested.
- The order lifecycle is modeled as durable state plus external evidence; a cancel request or stop trigger is not proof of a final fill.
- Strategy success is not determined by one metric. Results can be `FAIL` or `INCONCLUSIVE`; no profit or AI uplift is promised.
- The prior roadmap’s multiple locations are consolidated into §46 and a single implementation backlog in §47.

## 8. Objective Specification Readiness Score

| Dimension | Score | Reason |
|---|---:|---|
| Architecture boundaries and data-flow clarity | 18/20 | Logical components, consistency boundaries and modular-first deployment are explicit; final venue/product scope is open |
| Trading/risk math and position management | 17/20 | Linear-product sizing, units, caps, fail-closed cases and separate position-add mechanisms are specified; risk appetite/venue profile remains owner-approved |
| Execution lifecycle and reconciliation | 17/20 | State graph, unknown outcomes, race conditions, reservations and recovery are specified; adapter behavior is not validated against a real selected venue here |
| Research/backtest/statistical discipline | 14/15 | Data leakage, holdout, multiple testing, costs and uncertainty are defined; concrete strategy thresholds and data profile remain open |
| Security, SRE, observability and cost | 12/15 | Threat model, modes, release/DR/alerts and budget constraints are covered; numeric targets/channels/retention require approval |
| Implementability, backlog and traceability | 6/10 | IDs, criteria, gates, backlog and source migration are present; no repo checkout, current code mapping or implementation-test evidence is available |
| **Total** | **84/100** | Strong normative specification; not a code-readiness or Live-authorization score |

Why not 90–100: project-specific decisions are not approved, the current implementation cannot be traced against the requirements, venue semantics have not been tested, and several numeric gates depend on actual use case, capital, instrument and operating budget. These are material limitations, not cosmetic omissions.

## 9. Recommended Implementation Sequence

1. **BL-001:** obtain the current repository and authoritative documents, record commit/branch, re-check prior audit findings and map requirements to code/tests.
2. **BL-002…BL-004:** approve product model, venue/product/account profile, baseline strategy and numeric risk policy. Do not implement Live assumptions before this.
3. **BL-005…BL-008:** implement data contracts/PIT, deterministic features/strategy, Tier B backtest, research registry and protected holdout.
4. **BL-009…BL-012:** build accounting ledger, atomic portfolio/risk reservation, durable execution state machine, reconciliation and protective exit workflow.
5. **BL-013…BL-015:** control plane, credential isolation, observability, alerts, runbooks and restore.
6. **BL-016…BL-018:** Paper/Shadow/Testnet (where available) only after prior gates; collect evidence over pre-approved windows.
7. **BL-017 / AI gate:** revalidate current provider implementation and keep AI shadow-only until ablation proves incremental value and cost/latency are accepted.
8. **BL-019:** Limited Live only after gates G0–G10, signed risk policy and explicit human arming.
9. **BL-020:** add a new market, strategy, leverage class, averaging policy or agent only through new ADR and relevant gate re-run.

## 10. MVP Readiness Criteria

MVP can be considered technically ready for **non-live controlled validation** when:

- the selected product/venue profile and a simple deterministic baseline exist;
- source permissions, PIT behavior and dataset manifests are proven;
- Tier B backtest has an explicit cost/fill model and adverse intrabar rules;
- account/position/PNL calculations reconcile independently;
- atomic Risk Engine reservations pass concurrency and fail-closed tests;
- the Order Intent/state machine handles unknown submit, partial fills, cancellation races, restart and reconciliation;
- the exact protective-exit workflow is tested;
- Shadow/Paper environments cannot accidentally reach Live endpoints;
- critical logs, metrics, alerting, backups and runbooks are exercised;
- all Critical requirements are traced to tests and artifacts.

MVP does **not** mean a profitable strategy has been found. A strategy must independently pass the Quant Gate; inconclusive evidence does not become a pass merely because the platform works.

## 11. Requirements for Limited Live

Limited Live remains prohibited until all of the following are complete and signed:

- current repository/code audit against v3, including retesting historical D-01…D-14 if applicable;
- exact venue/account/product and accounting profile;
- signed numeric risk limits, session resets, stress scenarios, market-data freshness and execution cost ranges;
- instrument/venue capability matrix and demonstrated protective order and `SUBMIT_UNKNOWN` recovery behavior;
- point-in-time clean independent validation with predeclared quantitative thresholds and a sealed or properly controlled holdout;
- Paper/Shadow with pre-approved duration/sample and no critical unresolved incidents;
- restricted API key permissions, no withdrawal rights where supported, isolated environments and protected Live arming;
- alert routing, on-call operator, incident runbooks, backup/restore and tested rollback;
- a release manifest with exact code/config/risk/strategy/adapter versions, allowed instruments, maximum approved exposure, stop conditions, approvers and review date.

No single PnL, Sharpe, win rate, successful compilation or passing unit-test suite substitutes for these conditions.

## 12. Final Statement

AuraQuant v3.0 is an improved **specification proposal**, not evidence that a trading bot is implemented, profitable or safe to deploy. It resolves the principal design gaps from the v2 document audit at the specification level, narrows unsafe or unevidenced features out of the initial live scope, and defines what proof must exist before promotion.

The next mandatory action is to provide the actual current repository and approve the blocking product/risk decisions. Until that has happened, statuses concerning current code remain `UNVERIFIED`, and Live remains `BLOCKED`.
