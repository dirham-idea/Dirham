// Thresholds match the exact stage_message progress values the backend job
// reports (see backend/app/services/jobs.py) — these checklists reflect the
// real pipeline, not a decorative fake sequence. Shared between the contract
// write flow and the contract detail page, since both can show a job's live
// processing screen.

export const SEGMENTATION_CHECKLIST = [
  { threshold: 10, label: "Reading contract text" },
  { threshold: 30, label: "Segmenting into clauses" },
  { threshold: 80, label: "Saving extracted clauses" },
];

export const COMPLIANCE_CHECKLIST = [
  { threshold: 10, label: "Loading clauses" },
  { threshold: 30, label: "Running compliance and tariff risk agents" },
  { threshold: 85, label: "Saving findings" },
];

export const SEGMENTATION_TIPS = [
  "AI is splitting your contract into individually addressable clauses.",
  "Clause boundaries are detected from headings, numbering, and structure.",
  "This usually takes under a minute for most contracts.",
];

export const COMPLIANCE_TIPS = [
  "Cross-checking every clause against your company policy library.",
  "Flagging vague terms, missing protections, and financial risk.",
  "Two specialist agents run in parallel: compliance and tariff/financial.",
];
