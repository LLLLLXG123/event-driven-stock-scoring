# Integrity Audit

- Output directory: `paper_rewriting_output`
- Total findings: 5
- LaTeX gate: READY

> This report teaches, not just checks. Each finding includes a root cause, a concrete fix, what happens downstream if unfixed, and why this pattern matters.

## Summary

| Dimension | Status | Findings |
|---|---|---|
| Artifact Chain | CLEAN | 1 |
| Reasoning Depth | CLEAN | 1 |
| Evidence Chain | CLEAN | 1 |
| Integrity Patterns | WARNINGS | 2 |

## Artifact Chain

**ART-000** ✅ All 8 required artifacts present

---

## Reasoning Depth

**RSN-000** ✅ All 44 rationale rows have adequate depth

---

## Evidence Chain

**EVD-000** ✅ Claims are adequately linked to evidence

---

## Integrity Patterns

### ⚠️ INT-001 — WARNING

**What was found:** Suspicious p-values found (without visible test statistics): ['p < 0.05', 'p < 0.05', 'p < 0.05', 'p < 0.05']

**Root cause:** AI-generated text tends to produce neat p-values (p<0.01, p<0.05) without reporting the actual statistical test used, the test statistic, or effect sizes.

**Fix:** For each flagged p-value: add the test name (e.g., t-test, ANOVA), the test statistic (t=, F=, χ²=), degrees of freedom, and effect size. If these values aren't known, the p-value should not be in the paper.

**Downstream impact:** Statistical reviewers will immediately flag incomplete statistics. Journals increasingly reject papers with insufficient statistical reporting.

**Why this matters:** P-values like p<0.01 or p=0.05 that appear without explicit test statistics (F-value, t-value, degrees of freedom) are a hallmark of AI-generated results sections. Real statistical reporting includes the test name, test statistic, degrees of freedom, and effect size alongside the p-value.

### ⚠️ INT-002 — WARNING

**What was found:** Weak assertion words used: clearly

**Root cause:** Rhetorical shortcuts often appear when the underlying reasoning is thin. The writer is asserting confidence rather than demonstrating it through evidence.

**Fix:** Search for each weak word. Replace with concrete evidence or remove the assertion. Instead of 'Clearly, X improves Y', write 'X improved Y by 23% (Table 2, p<0.01)'.

**Downstream impact:** Weak assertions reduce credibility with expert readers. They signal that the writer is persuading rather than proving.

**Why this matters:** Words like 'clearly', 'obviously', and 'undoubtedly' are rhetorical shortcuts. In academic writing, if something is clear, you don't need to say it is — the evidence should make it clear. These words often mask gaps in reasoning.

---
