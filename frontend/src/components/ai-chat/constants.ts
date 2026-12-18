// Example prompts shown to a new chat — just starting points for the real
// assistant to answer for real, never canned responses (see #62, D-12: the
// old AI_RESPONSES map with fabricated sources/confidence scores is gone).
// The assistant answers about the user's contracts and about the law, so a
// new chat offers both.
export const SUGGESTED_QUESTIONS = [
  "Which of my contracts still need review?",
  "Can personal data be sent abroad under Algerian law?",
  "Quelle est la durée maximale d'une période d'essai ?",
  "Which contracts have high-severity findings?",
  "ما هي شروط معالجة المعطيات ذات الطابع الشخصي؟",
  "What do my policies require on confidentiality?",
];

// Asked when a contract is picked: "this contract" then has a referent.
export const CONTRACT_QUESTIONS = [
  "Summarize this contract's key risks",
  "What does the termination clause say?",
  "Which clauses conflict with my policies?",
  "Is this contract's termination clause legal under Algerian law?",
];
