import { CONTRACT_QUESTIONS, SUGGESTED_QUESTIONS } from "./constants";

interface SuggestedQuestionsProps {
  onSelect: (question: string) => void;
  /** A contract is picked, so questions about "this contract" make sense. */
  withContract?: boolean;
  /** Overrides the default list (the law assistant has its own). */
  questions?: string[];
}

export function SuggestedQuestions({ onSelect, withContract, questions: custom }: SuggestedQuestionsProps) {
  const questions = custom ?? (withContract ? CONTRACT_QUESTIONS : SUGGESTED_QUESTIONS);
  return (
    <div className="flex gap-2 overflow-x-auto pb-2 scrollbar-hidden items-center">
      <span className="text-xs text-muted-foreground font-medium whitespace-nowrap">
        Try asking
      </span>
      {questions.map((question, index) => (
        <button
          key={index}
          onClick={() => onSelect(question)}
          className="shrink-0 px-3 py-1.5 text-xs rounded-full border hover:border-primary hover:bg-primary/5 transition-colors whitespace-nowrap"
        >
          <span dir="auto">{question}</span>
        </button>
      ))}
    </div>
  );
}
