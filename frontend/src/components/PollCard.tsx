import { useEffect, useRef, type ReactNode } from 'react';

import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group';
import type { PollOption, PollQuestion, UserPollStatus } from '@/lib/api';
import hljs from '@/lib/syntax-highlighter';

interface PollCardProps {
  question: PollQuestion;
  lastResult?: UserPollStatus['last_result'];
  isLocked?: boolean;
  isSubmitting?: boolean;
  /** The button in the corner. */
  action?: ReactNode;
  /** What stands above the question: the outcome or the rules. */
  children?: ReactNode;
  onSelect: (optionId: number) => void;
  onSubmit: () => void;
}

/** The weekly question with its answers, and next to its form in the admin. */
const PollCard = ({ question, lastResult = null, isLocked = false, isSubmitting = false, action, children, onSelect, onSubmit }: PollCardProps) => {
  const codeBlockRef = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!codeBlockRef.current) return;
    delete codeBlockRef.current.dataset.highlighted; // another text in the same place
    codeBlockRef.current.textContent = question.task_description;
    hljs.highlightElement(codeBlockRef.current);
  }, [question.task_description]);

  const getOptionStyles = (opt: PollOption) => {
    const base = "flex cursor-pointer items-start gap-3 rounded-2xl border px-4 py-4 transition-[background-color,border-color,box-shadow,transform] duration-200 hover:-translate-y-0.5 hover:shadow-md motion-reduce:hover:translate-y-0";
    if (!lastResult || lastResult.questionId !== question.id) {
      return `${base} border-border hover:bg-muted/50`;
    }
    const isSelected = lastResult.selected === opt.key;
    const isCorrect = lastResult.correct === opt.key;
    if (isSelected && isCorrect) return `${base} border-emerald-400 bg-emerald-100 text-emerald-900`;
    if (isSelected && !isCorrect) return `${base} border-red-400 bg-red-100 text-red-900`;
    if (!isSelected && isCorrect) return `${base} border-emerald-300 bg-emerald-50 text-emerald-900`;
    return `${base} border-border hover:bg-muted/50`;
  };

  return (
    <Card className="mx-auto max-w-3xl overflow-hidden bg-card/90 shadow-xl shadow-primary/5">
      <CardHeader className="flex flex-col gap-3 border-b border-border/60 bg-gradient-to-r from-primary/10 to-transparent sm:flex-row sm:items-start sm:justify-between">
        <div>
          <CardTitle className="text-2xl">{question.title}</CardTitle>
          <CardDescription>{question.subtitle}</CardDescription>
        </div>
        {action}
      </CardHeader>
      <CardContent className="space-y-6">
        {children}

        {(question.image_url || question.task_description) && (
          <div className="space-y-4 rounded-2xl border border-border/60 bg-muted/35 p-4 sm:p-5">
            {question.image_url && (
              <img
                src={question.image_url}
                alt={question.title}
                className="mb-4 max-h-96 w-full rounded-md object-contain"
              />
            )}
            {question.task_description && (
              <pre className="whitespace-pre-wrap break-words text-sm">
                <code ref={codeBlockRef} className="language-python" />
              </pre>
            )}
          </div>
        )}

        <RadioGroup
          aria-label="Отговори"
          onValueChange={(val) => onSelect(Number(val))}
          className="space-y-3"
          disabled={isLocked || isSubmitting}
        >
          {question.options.map((opt) => (
            <label key={opt.id} className={getOptionStyles(opt)}>
              <RadioGroupItem value={opt.id.toString()} className="mt-1 self-start" />
              <div className="flex-1 space-y-2">
                <div className="flex items-center gap-2">
                  <Badge variant="secondary" className="uppercase">{opt.key}</Badge>
                  <span>{opt.text}</span>
                </div>
                {opt.image_url && (
                  <img
                    src={opt.image_url}
                    alt={`Опция ${opt.key}`}
                    className="mt-2 max-h-64 w-full rounded-md object-contain"
                  />
                )}
              </div>
              {lastResult && lastResult.questionId === question.id && (
                <div className="ml-auto flex self-start items-center gap-2 text-xs font-semibold">
                  {lastResult.selected === opt.key && lastResult.correct === opt.key && (
                    <Badge variant="secondary" className="bg-emerald-100 text-emerald-900">Ваш избор · Верен</Badge>
                  )}
                  {lastResult.selected === opt.key && lastResult.correct !== opt.key && (
                    <Badge variant="secondary" className="bg-red-100 text-red-900">Ваш избор</Badge>
                  )}
                  {lastResult.correct === opt.key && lastResult.selected !== opt.key && (
                    <Badge variant="secondary" className="bg-emerald-100 text-emerald-900">Верен отговор</Badge>
                  )}
                </div>
              )}
            </label>
          ))}
        </RadioGroup>

        <Button onClick={onSubmit} className="w-full sm:w-auto" disabled={isLocked || isSubmitting}>
          {isSubmitting ? "Изпращане..." : "Изпрати"}
        </Button>
      </CardContent>
    </Card>
  );
};

/** What everybody reads above a question that they have not answered yet. */
export const PollRules = () => (
  <div className="rounded-2xl border border-border/60 bg-muted/30 px-4 py-3 text-sm leading-relaxed text-muted-foreground">
    Можете да отговорите само веднъж на всяка активна анкета. Успех!
  </div>
);

export default PollCard;
