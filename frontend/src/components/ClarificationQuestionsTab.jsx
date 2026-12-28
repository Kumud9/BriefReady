import React, { useEffect, useMemo, useState } from 'react';
import { CheckCircle2, Loader2, MessageSquare, RefreshCw } from 'lucide-react';
import { CopyMorphIcon } from './CopyMorphIcon.jsx';
import { InlineErrorBanner } from './InlineErrorBanner.jsx';
import {
  formatQuestionsAsText,
  sortQuestionsByPriority,
} from '../utils/exportBrief.js';

const PRIORITY_STYLES = {
  P1: {
    badge: 'bg-missing-bg text-missing',
    label: 'Blocks important project decisions or development.',
  },
  P2: {
    badge: 'bg-unclear-bg text-unclear',
    label: 'Influences implementation, scope or delivery.',
  },
  P3: {
    badge: 'bg-paper-subtle text-muted',
    label: 'Optional preferences or lower-impact details.',
  },
};

export function ClarificationQuestionsTab({
  questions,
  resolvedClarifications = [],
  focusedQuestionId = null,
  onClearFocusedQuestion,
  onOpenDecisions,
  sessionId = null,
  isSessionExpired = false,
  pendingAnswers = {},
  onChangePendingAnswer,
  clarificationResults = {},
  isSessionLoading = false,
  sessionError = null,
  onDismissSessionError,
  onGenerateSession,
  onSubmitAnswer,
  onRegenerateBrief,
}) {
  const [priorityFilter, setPriorityFilter] = useState('all');
  const [unresolvedOnly, setUnresolvedOnly] = useState(false);
  const [copiedId, setCopiedId] = useState(null);
  const [copiedAll, setCopiedAll] = useState(false);
  const [answeringId, setAnsweringId] = useState(null);
  const [localDrafts, setLocalDrafts] = useState({});
  const [submittingId, setSubmittingId] = useState(null);
  const [showResolvedHistory, setShowResolvedHistory] = useState(false);

  const getDraft = (questionId) =>
    pendingAnswers[questionId] ?? localDrafts[questionId] ?? '';

  const setDraft = (questionId, nextValue) => {
    if (onChangePendingAnswer) {
      onChangePendingAnswer(questionId, nextValue);
    } else {
      setLocalDrafts((prev) => ({ ...prev, [questionId]: nextValue }));
    }
  };

  useEffect(() => {
    if (!focusedQuestionId) return;
    const exists = questions.some((q) => q.id === focusedQuestionId);
    if (exists) {
      setPriorityFilter('all');
      setUnresolvedOnly(false);
      setAnsweringId(focusedQuestionId);
      window.setTimeout(() => {
        const el = document.getElementById(`question-${focusedQuestionId}`);
        if (el) {
          el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        }
      }, 60);
    }
    if (onClearFocusedQuestion) {
      onClearFocusedQuestion();
    }
  }, [focusedQuestionId, questions, onClearFocusedQuestion]);

  const sorted = useMemo(() => sortQuestionsByPriority(questions), [questions]);

  const counts = useMemo(() => {
    const result = { all: sorted.length, P1: 0, P2: 0, P3: 0, unresolved: 0, resolvedPending: 0 };
    for (const q of sorted) {
      if (result[q.priority] !== undefined) result[q.priority] += 1;
      if (clarificationResults[q.id]?.resolved) {
        result.resolvedPending += 1;
      } else {
        result.unresolved += 1;
      }
    }
    return result;
  }, [sorted, clarificationResults]);

  const visible = useMemo(() => {
    return sorted.filter((q) => {
      if (priorityFilter !== 'all' && q.priority !== priorityFilter) {
        return false;
      }
      if (unresolvedOnly && clarificationResults[q.id]?.resolved) {
        return false;
      }
      return true;
    });
  }, [sorted, priorityFilter, unresolvedOnly, clarificationResults]);

  const hasSubmittedAnswers = Object.values(clarificationResults).some(
    (entry) => Boolean(entry?.resolved)
  );

  const copyText = async (text, onSuccess) => {
    try {
      await navigator.clipboard.writeText(text);
      onSuccess();
    } catch {
      const helper = document.createElement('textarea');
      helper.value = text;
      helper.style.position = 'fixed';
      helper.style.opacity = '0';
      document.body.appendChild(helper);
      helper.select();
      document.execCommand('copy');
      document.body.removeChild(helper);
      onSuccess();
    }
  };

  const handleCopyOne = (item) => {
    copyText(item.question, () => {
      setCopiedId(item.id);
      window.setTimeout(() => setCopiedId((prev) => (prev === item.id ? null : prev)), 1800);
    });
  };

  const handleCopyAll = () => {
    copyText(formatQuestionsAsText(visible), () => {
      setCopiedAll(true);
      window.setTimeout(() => setCopiedAll(false), 1800);
    });
  };

  const handleSubmitDraft = async (event, questionId) => {
    event.preventDefault();
    const draft = getDraft(questionId);
    if (!onSubmitAnswer || !draft.trim() || submittingId || isSessionExpired) return;
    setSubmittingId(questionId);
    try {
      const result = await onSubmitAnswer(questionId, draft);
      if (result) {
        setDraft(questionId, '');
        if (result.resolved) {
          setAnsweringId(null);
        }
      }
    } finally {
      setSubmittingId(null);
    }
  };

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div
          className="flex flex-wrap items-center gap-x-4 gap-y-1.5"
          role="group"
          aria-label="Filter questions by priority"
        >
          {['all', 'P1', 'P2', 'P3'].map((key) => {
            const isSelected = priorityFilter === key;
            return (
              <button
                key={key}
                type="button"
                onClick={() => setPriorityFilter(key)}
                aria-pressed={isSelected}
                className={`inline-flex items-center gap-1.5 text-xs transition-colors ${
                  isSelected
                    ? 'font-semibold text-ink underline decoration-ink underline-offset-4'
                    : 'font-medium text-muted hover:text-ink'
                }`}
              >
                <span>{key === 'all' ? 'All' : key}</span>
                <span className="font-mono text-[11px] text-subtle tabular-nums">
                  {counts[key]}
                </span>
              </button>
            );
          })}

          {sorted.length > 0 && (
            <button
              type="button"
              onClick={() => setUnresolvedOnly((prev) => !prev)}
              aria-pressed={unresolvedOnly}
              className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium transition-colors ${
                unresolvedOnly
                  ? 'border-ink bg-ink text-white'
                  : 'border-rule bg-surface text-muted hover:border-rule-strong hover:text-ink'
              }`}
            >
              <span>Unresolved only</span>
              <span className="font-mono tabular-nums">{counts.unresolved}</span>
            </button>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {!sessionId && onGenerateSession && (
            <button
              type="button"
              onClick={onGenerateSession}
              disabled={isSessionLoading}
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-rule bg-surface px-3 text-xs font-medium text-ink transition-all duration-150 hover:border-rule-strong hover:bg-paper-subtle disabled:opacity-50"
            >
              {isSessionLoading ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  <span>Generating Brief…</span>
                </>
              ) : (
                <span>Generate Final Brief</span>
              )}
            </button>
          )}

          {sessionId && !isSessionExpired && onRegenerateBrief && (
            <button
              type="button"
              onClick={onRegenerateBrief}
              disabled={isSessionLoading || !hasSubmittedAnswers}
              title={
                hasSubmittedAnswers
                  ? 'Regenerate updated brief with clarification answers'
                  : 'Submit at least one clarification answer first'
              }
              className="inline-flex h-8 items-center gap-1.5 rounded-md bg-ink px-3 text-xs font-medium text-white transition-all duration-150 hover:bg-[#2E2A27] disabled:opacity-45"
            >
              {isSessionLoading ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  <span>Updating Brief…</span>
                </>
              ) : (
                <>
                  <RefreshCw className="h-3 w-3" aria-hidden="true" />
                  <span>Update Brief</span>
                </>
              )}
            </button>
          )}

          {sorted.length > 0 && (
            <button
              type="button"
              onClick={handleCopyAll}
              aria-live="polite"
              className={`inline-flex h-8 items-center gap-1.5 rounded-md border px-3 text-xs font-medium transition-all duration-200 ${
                copiedAll
                  ? 'border-confirmed-border bg-confirmed-bg text-confirmed'
                  : 'border-rule bg-surface text-ink hover:border-rule-strong hover:bg-paper-subtle'
              }`}
            >
              <CopyMorphIcon copied={copiedAll} className="h-3.5 w-3.5" />
              <span>{copiedAll ? 'Copied' : 'Copy Questions'}</span>
            </button>
          )}
        </div>
      </div>

      {sessionError && (
        <InlineErrorBanner
          error={sessionError}
          onRetry={
            sessionError.status === 410 ||
            sessionError.code === 'SESSION_EXPIRED' ||
            sessionError.status === 404
              ? onGenerateSession
              : hasSubmittedAnswers && onRegenerateBrief
                ? onRegenerateBrief
                : null
          }
          retryLabel={
            sessionError.status === 410 ||
            sessionError.code === 'SESSION_EXPIRED' ||
            sessionError.status === 404
              ? 'Start new brief session'
              : 'Retry update'
          }
          onDismiss={onDismissSessionError}
        />
      )}

      {counts.resolvedPending > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-confirmed-border bg-confirmed-bg px-3.5 py-2.5 text-xs text-confirmed">
          <span>
            <strong className="font-semibold">{counts.resolvedPending}</strong>{' '}
            {counts.resolvedPending === 1 ? 'clarification answered' : 'clarifications answered'} — click{' '}
            <strong className="font-semibold">Update Brief</strong> to apply to requirements and deliverables.
          </span>
        </div>
      )}

      {sorted.length === 0 ? (
        <div className="border-t border-rule py-8 text-sm text-muted space-y-2">
          <p>All clarification questions are resolved.</p>
          {resolvedClarifications.length > 0 && onOpenDecisions && (
            <button
              type="button"
              onClick={onOpenDecisions}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-confirmed underline decoration-confirmed-border underline-offset-4 hover:decoration-confirmed"
            >
              <span>View {resolvedClarifications.length} client decision{resolvedClarifications.length === 1 ? '' : 's'} in Clarification History</span>
            </button>
          )}
        </div>
      ) : visible.length === 0 ? (
        <p className="border-t border-rule py-8 text-sm text-muted">
          No questions match the current filter.
        </p>
      ) : (
        <ol className="divide-y divide-rule border-t border-rule">
          {visible.map((q, index) => {
            const style = PRIORITY_STYLES[q.priority] || PRIORITY_STYLES.P3;
            const isCopied = copiedId === q.id;
            const currentDraft = getDraft(q.id);
            const hasSavedDraft = Boolean(currentDraft.trim());
            const isAnswering = answeringId === q.id || hasSavedDraft;
            const isSubmitting = submittingId === q.id;
            const answerState = clarificationResults[q.id];
            const isResolved = Boolean(answerState?.resolved);
            const needsFollowUp = answerState?.status === 'needs_follow_up';

            return (
              <li
                key={q.id}
                id={`question-${q.id}`}
                className={`group py-4 ${
                  !isResolved ? 'border-l-2 border-l-transparent pl-0' : 'opacity-80'
                }`}
              >
                <div className="flex items-start justify-between gap-4">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`inline-flex items-center rounded px-1.5 py-0.5 font-mono text-[11px] font-medium ${style.badge}`}
                      >
                        {q.priority}
                      </span>
                      <span
                        className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-medium ${
                          isResolved
                            ? 'bg-confirmed-bg text-confirmed'
                            : needsFollowUp
                              ? 'bg-unclear-bg text-unclear'
                              : q.priority === 'P1'
                                ? 'bg-missing-bg text-missing'
                                : 'bg-unclear-bg text-unclear'
                        }`}
                      >
                        {isResolved
                          ? 'Answered'
                          : needsFollowUp
                            ? 'Needs follow-up'
                            : 'Unresolved'}
                      </span>
                      {q.topic && (
                        <span className="font-sans text-[11px] font-medium tracking-[0.04em] text-subtle uppercase">
                          {q.topic}
                        </span>
                      )}
                      <span className="font-mono text-[11px] text-subtle tabular-nums">
                        {String(index + 1).padStart(2, '0')}
                      </span>
                      {hasSavedDraft && (
                        <span className="rounded bg-paper-subtle px-1.5 py-0.5 text-[10px] font-medium text-muted">
                          Draft saved
                        </span>
                      )}
                    </div>

                    <p className="mt-2 text-[15px] leading-relaxed text-ink">
                      {q.question}
                    </p>
                    {q.originalQuestion && q.originalQuestion !== q.question && (
                      <p className="mt-1 text-xs text-subtle">
                        Original question: {q.originalQuestion}
                      </p>
                    )}

                    {q.rationale && (
                      <p className="mt-1 text-[13px] leading-relaxed text-muted">
                        {q.rationale}
                      </p>
                    )}

                    <p className="mt-1 text-[11px] leading-relaxed text-subtle">
                      <span className="font-medium text-muted">
                        {q.priorityLabel || `${q.priority}: ${style.label}`}
                      </span>
                      {q.priorityReason && (
                        <span> — {q.priorityReason}</span>
                      )}
                    </p>

                    {answerState && (
                      <div className="mt-2.5 border-l-2 border-rule-strong pl-3 text-xs">
                        <span
                          className={`font-medium ${
                            answerState.resolved ? 'text-confirmed' : 'text-unclear'
                          }`}
                        >
                          {answerState.resolved
                            ? 'Answered'
                            : answerState.status === 'needs_follow_up'
                              ? 'Needs follow-up'
                              : 'Unresolved'}
                        </span>
                        <span className="mx-1.5 text-subtle">·</span>
                        <span className="text-muted">{answerState.reason}</span>
                        {answerState.follow_up_question &&
                          answerState.follow_up_question !== q.question && (
                            <p className="mt-1 text-ink">
                              Follow-up: {answerState.follow_up_question}
                            </p>
                          )}
                      </div>
                    )}

                    {sessionId && !isSessionExpired && isAnswering && (
                      <form
                        onSubmit={(event) => handleSubmitDraft(event, q.id)}
                        className="mt-3 flex flex-wrap items-center gap-2"
                      >
                        <input
                          type="text"
                          value={currentDraft}
                          onChange={(event) => setDraft(q.id, event.target.value)}
                          placeholder="Enter client's clarification answer…"
                          aria-label={`Answer for ${q.question}`}
                          disabled={isSubmitting}
                          className="h-9 w-full min-w-0 rounded-md border border-rule bg-surface px-2.5 text-xs text-ink focus:border-ink focus:outline-none sm:h-8 sm:min-w-[220px] sm:flex-1"
                        />
                        <button
                          type="submit"
                          disabled={!currentDraft.trim() || isSubmitting}
                          className="inline-flex h-8 items-center gap-1.5 rounded-md bg-ink px-3 text-xs font-medium text-white disabled:opacity-45"
                        >
                          {isSubmitting ? 'Saving…' : 'Submit'}
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setAnsweringId(null);
                            setDraft(q.id, '');
                          }}
                          className="inline-flex h-8 items-center px-2 text-xs text-muted hover:text-ink"
                        >
                          Cancel
                        </button>
                      </form>
                    )}
                  </div>

                  <div className="flex shrink-0 items-center gap-1">
                    {sessionId && !isSessionExpired && onSubmitAnswer && (
                      <button
                        type="button"
                        onClick={() => {
                          if (isAnswering && !hasSavedDraft) {
                            setAnsweringId(null);
                          } else {
                            setAnsweringId(q.id);
                          }
                        }}
                        className="inline-flex h-8 items-center gap-1 rounded-md px-2 text-xs font-medium text-muted transition-colors hover:bg-paper-subtle hover:text-ink"
                      >
                        <MessageSquare className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Answer</span>
                      </button>
                    )}

                    <button
                      type="button"
                      onClick={() => handleCopyOne(q)}
                      aria-label={
                        isCopied
                          ? `Copied question ${index + 1}`
                          : `Copy question ${index + 1}`
                      }
                      className={`inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md transition-all duration-200 ${
                        isCopied
                          ? 'bg-confirmed-bg text-confirmed'
                          : 'text-subtle opacity-100 hover:bg-paper-subtle hover:text-ink sm:opacity-0 sm:group-focus-within:opacity-100 sm:group-hover:opacity-100'
                      }`}
                    >
                      <CopyMorphIcon copied={isCopied} className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              </li>
            );
          })}
        </ol>
      )}

      {resolvedClarifications.length > 0 && (
        <div className="border-t border-rule pt-4">
          <button
            type="button"
            onClick={() => setShowResolvedHistory((prev) => !prev)}
            className="inline-flex items-center gap-2 text-xs font-medium text-confirmed hover:underline"
          >
            <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
            <span>
              {showResolvedHistory ? 'Hide' : 'Show'} {resolvedClarifications.length} resolved{' '}
              {resolvedClarifications.length === 1 ? 'clarification' : 'clarifications'}
            </span>
          </button>

          {showResolvedHistory && (
            <ul className="mt-3 divide-y divide-rule border-t border-rule">
              {resolvedClarifications.map((entry, idx) => (
                <li key={`${entry.questionId || entry.question_id || idx}`} className="py-3 text-xs">
                  <p className="font-medium text-ink">
                    {entry.questionId || entry.question_id ? `[${entry.questionId || entry.question_id}] ` : ''}
                    {entry.questionText || entry.original_question}
                  </p>
                  <p className="mt-1 text-confirmed">Client answer: “{entry.answer}”</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
