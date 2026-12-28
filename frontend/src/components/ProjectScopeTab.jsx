import React, { useMemo } from 'react';
import { ArrowRight, Ban, CheckCircle2, HelpCircle, AlertTriangle } from 'lucide-react';
import { StatusMicroIcon } from './EditorialVisuals.jsx';

export function ProjectScopeTab({
  items = [],
  explicitExclusions = [],
  questions = [],
  onSelectRequirement,
  onOpenQuestion,
}) {
  const confirmedItems = useMemo(
    () => items.filter((item) => item.status === 'confirmed'),
    [items]
  );
  const unclearItems = useMemo(
    () => items.filter((item) => item.status === 'unclear'),
    [items]
  );
  const missingItems = useMemo(
    () => items.filter((item) => item.status === 'missing'),
    [items]
  );

  // Only display explicit exclusions that have supporting source/clarification evidence.
  const verifiedExclusions = useMemo(
    () =>
      explicitExclusions.filter(
        (ex) => Array.isArray(ex.evidenceQuotes) && ex.evidenceQuotes.length > 0
      ),
    [explicitExclusions]
  );

  return (
    <div className="animate-fade-in space-y-7">
      {/* 1. Confirmed Scope */}
      <section aria-label="Confirmed scope" className="space-y-3">
        <div className="flex items-center justify-between gap-2 border-b border-rule pb-2">
          <div className="flex items-center gap-2">
            <StatusMicroIcon status="confirmed" className="h-3.5 w-3.5 text-confirmed" />
            <h3 className="font-sans text-[11px] font-semibold tracking-[0.06em] text-ink uppercase">
              1. Confirmed Scope
            </h3>
          </div>
          <span className="font-mono text-[11px] text-subtle tabular-nums">
            {confirmedItems.length}
          </span>
        </div>

        {confirmedItems.length === 0 ? (
          <p className="text-xs text-muted">
            No confirmed requirements yet. Clarify open questions before locking scope.
          </p>
        ) : (
          <ul className="divide-y divide-rule">
            {confirmedItems.map((item) => (
              <li key={item.id} className="flex items-start justify-between gap-3 py-2.5">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-medium text-ink">{item.label}</span>
                    <span className="rounded bg-paper-subtle px-1.5 py-0.5 text-[10px] font-medium text-muted">
                      {item.category}
                    </span>
                  </div>
                  {item.summary && (
                    <p className="mt-0.5 text-xs leading-relaxed text-muted">{item.summary}</p>
                  )}
                </div>
                {onSelectRequirement && (
                  <button
                    type="button"
                    onClick={() => onSelectRequirement(item.id)}
                    className="inline-flex shrink-0 items-center gap-1 text-xs font-medium text-muted hover:text-ink"
                  >
                    <span>Inspect</span>
                    <ArrowRight className="h-3 w-3" aria-hidden="true" />
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* 2. Unclear Requirements */}
      <section aria-label="Unclear requirements" className="space-y-3">
        <div className="flex items-center justify-between gap-2 border-b border-rule pb-2">
          <div className="flex items-center gap-2">
            <StatusMicroIcon status="unclear" className="h-3.5 w-3.5 text-unclear" />
            <h3 className="font-sans text-[11px] font-semibold tracking-[0.06em] text-ink uppercase">
              2. Unclear Requirements
            </h3>
          </div>
          <span className="font-mono text-[11px] text-subtle tabular-nums">
            {unclearItems.length}
          </span>
        </div>

        {unclearItems.length === 0 ? (
          <p className="text-xs text-muted">No ambiguous requirements remaining.</p>
        ) : (
          <ul className="divide-y divide-rule">
            {unclearItems.map((item) => (
              <li key={item.id} className="flex items-start justify-between gap-3 py-2.5">
                <div className="min-w-0 flex-1">
                  <span className="text-sm font-medium text-ink">{item.label}</span>
                  <p className="mt-0.5 text-xs text-unclear">
                    {item.ambiguityFlag || item.summary}
                  </p>
                </div>
                {onSelectRequirement && (
                  <button
                    type="button"
                    onClick={() => onSelectRequirement(item.id)}
                    className="inline-flex shrink-0 items-center gap-1 text-xs font-medium text-muted hover:text-ink"
                  >
                    <span>Review</span>
                    <ArrowRight className="h-3 w-3" aria-hidden="true" />
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* 3. Missing Decisions */}
      <section aria-label="Missing decisions" className="space-y-3">
        <div className="flex items-center justify-between gap-2 border-b border-rule pb-2">
          <div className="flex items-center gap-2">
            <StatusMicroIcon status="missing" className="h-3.5 w-3.5 text-missing" />
            <h3 className="font-sans text-[11px] font-semibold tracking-[0.06em] text-ink uppercase">
              3. Missing Decisions
            </h3>
          </div>
          <span className="font-mono text-[11px] text-subtle tabular-nums">
            {missingItems.length}
          </span>
        </div>

        {missingItems.length === 0 ? (
          <p className="text-xs text-muted">No missing scope decisions detected.</p>
        ) : (
          <ul className="divide-y divide-rule">
            {missingItems.map((item) => (
              <li key={item.id} className="flex items-start justify-between gap-3 py-2.5">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-medium text-ink">{item.label}</span>
                    <span className="rounded bg-missing-bg px-1.5 py-0.5 text-[10px] font-medium text-missing">
                      {item.category}
                    </span>
                  </div>
                  {item.summary && (
                    <p className="mt-0.5 text-xs text-muted">{item.summary}</p>
                  )}
                </div>
                {onSelectRequirement && (
                  <button
                    type="button"
                    onClick={() => onSelectRequirement(item.id)}
                    className="inline-flex shrink-0 items-center gap-1 text-xs font-medium text-muted hover:text-ink"
                  >
                    <span>Review</span>
                    <ArrowRight className="h-3 w-3" aria-hidden="true" />
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* 4. Explicit Exclusions */}
      <section aria-label="Explicit exclusions" className="space-y-3">
        <div className="flex items-center justify-between gap-2 border-b border-rule pb-2">
          <div className="flex items-center gap-2">
            <Ban className="h-3.5 w-3.5 text-ink" aria-hidden="true" />
            <h3 className="font-sans text-[11px] font-semibold tracking-[0.06em] text-ink uppercase">
              4. Explicit Exclusions
            </h3>
          </div>
          <span className="font-mono text-[11px] text-subtle tabular-nums">
            {verifiedExclusions.length}
          </span>
        </div>

        {verifiedExclusions.length === 0 ? (
          <p className="text-xs text-muted">
            No explicit exclusions stated in the original client request or clarifications.
          </p>
        ) : (
          <ul className="divide-y divide-rule">
            {verifiedExclusions.map((ex, idx) => (
              <li key={`ex-${idx}`} className="space-y-1 py-2.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm font-medium text-ink">{ex.item}</span>
                  <span className="inline-flex items-center gap-1 rounded-full bg-confirmed-bg px-2 py-0.5 text-[10px] font-medium text-confirmed">
                    <CheckCircle2 className="h-2.5 w-2.5" aria-hidden="true" />
                    Confirmed exclusion
                  </span>
                </div>
                <p className="text-xs text-muted">{ex.description}</p>
                <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                  <span className="font-medium text-subtle">Evidence:</span>
                  {ex.evidenceQuotes.map((quote, qIdx) => (
                    <code
                      key={`ex-${idx}-q-${qIdx}`}
                      className="rounded border border-rule bg-surface px-1.5 py-0.5 font-mono text-ink"
                    >
                      “{quote}”
                    </code>
                  ))}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* 5. Pending Client Decisions */}
      <section aria-label="Pending client decisions" className="space-y-3">
        <div className="flex items-center justify-between gap-2 border-b border-rule pb-2">
          <div className="flex items-center gap-2">
            <HelpCircle className="h-3.5 w-3.5 text-unclear" aria-hidden="true" />
            <h3 className="font-sans text-[11px] font-semibold tracking-[0.06em] text-ink uppercase">
              5. Pending Client Decisions
            </h3>
          </div>
          <span className="font-mono text-[11px] text-subtle tabular-nums">
            {questions.length}
          </span>
        </div>

        {questions.length === 0 ? (
          <p className="text-xs text-confirmed">All client clarification decisions have been resolved.</p>
        ) : (
          <ul className="divide-y divide-rule">
            {questions.map((q) => (
              <li key={q.id} className="flex items-start justify-between gap-3 py-2.5">
                <div className="min-w-0 flex-1 space-y-0.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-medium ${
                        q.priority === 'P1'
                          ? 'bg-missing-bg text-missing'
                          : q.priority === 'P2'
                            ? 'bg-unclear-bg text-unclear'
                            : 'bg-paper-subtle text-muted'
                      }`}
                    >
                      {q.priority}
                    </span>
                    {q.linkedItemName && (
                      <span className="text-[11px] font-medium text-subtle">
                        {q.linkedItemName}
                      </span>
                    )}
                  </div>
                  <p className="text-sm text-ink">{q.question}</p>
                </div>
                {onOpenQuestion && (
                  <button
                    type="button"
                    onClick={() => onOpenQuestion(q.id)}
                    className="inline-flex shrink-0 items-center gap-1 text-xs font-medium text-ink underline decoration-rule-strong underline-offset-4 hover:decoration-ink"
                  >
                    <span>Answer</span>
                    <ArrowRight className="h-3 w-3" aria-hidden="true" />
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
