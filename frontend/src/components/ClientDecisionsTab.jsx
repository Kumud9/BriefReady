import React, { useMemo, useState } from 'react';
import { ArrowRight, CheckCircle2, Clock, HelpCircle, MessageSquare } from 'lucide-react';

const STATUS_META = {
  answered: {
    label: 'Resolved',
    pill: 'bg-confirmed-bg text-confirmed',
  },
  needs_follow_up: {
    label: 'Needs follow-up',
    pill: 'bg-unclear-bg text-unclear',
  },
  unresolved: {
    label: 'Unresolved',
    pill: 'bg-missing-bg text-missing',
  },
};

function formatTimestamp(isoString) {
  if (!isoString) return null;
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function ClientDecisionsTab({
  clarificationHistory = [],
  resolvedClarifications = [],
  items = [],
  onSelectRequirement,
}) {
  const [filter, setFilter] = useState('all');

  // Prefer full chronological clarificationHistory; fall back to resolvedClarifications
  // if a session response only carried resolved records.
  const entries = useMemo(() => {
    const source =
      clarificationHistory.length > 0 ? clarificationHistory : resolvedClarifications;
    return [...source].reverse();
  }, [clarificationHistory, resolvedClarifications]);

  const counts = useMemo(() => {
    const stats = { all: entries.length, resolved: 0, pending: 0 };
    for (const entry of entries) {
      if (entry.resolved) {
        stats.resolved += 1;
      } else {
        stats.pending += 1;
      }
    }
    return stats;
  }, [entries]);

  const visible = useMemo(() => {
    if (filter === 'resolved') return entries.filter((e) => e.resolved);
    if (filter === 'pending') return entries.filter((e) => !e.resolved);
    return entries;
  }, [entries, filter]);

  const itemIds = useMemo(() => new Set(items.map((item) => item.id)), [items]);

  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div
          className="flex flex-wrap items-center gap-x-4 gap-y-1.5"
          role="group"
          aria-label="Filter client decisions by resolution status"
        >
          {[
            { key: 'all', label: 'All Decisions' },
            { key: 'resolved', label: 'Resolved' },
            { key: 'pending', label: 'Follow-up / Unresolved' },
          ].map((option) => {
            const isSelected = filter === option.key;
            return (
              <button
                key={option.key}
                type="button"
                onClick={() => setFilter(option.key)}
                aria-pressed={isSelected}
                className={`inline-flex items-center gap-1.5 text-xs transition-colors ${
                  isSelected
                    ? 'font-semibold text-ink underline decoration-ink underline-offset-4'
                    : 'font-medium text-muted hover:text-ink'
                }`}
              >
                <span>{option.label}</span>
                <span className="font-mono text-[11px] text-subtle tabular-nums">
                  {counts[option.key]}
                </span>
              </button>
            );
          })}
        </div>

        <span className="font-mono text-[11px] text-subtle">
          Clarification answers remain distinct from original request quotes
        </span>
      </div>

      {entries.length === 0 ? (
        <div className="border-t border-rule py-8 text-sm text-muted">
          <p>No client clarification decisions recorded yet.</p>
          <p className="mt-1 text-xs text-subtle">
            Submit answers in Clarification Questions to build a traceable decision log.
          </p>
        </div>
      ) : visible.length === 0 ? (
        <p className="border-t border-rule py-8 text-sm text-muted">
          No clarification records match the selected filter.
        </p>
      ) : (
        <ol className="divide-y divide-rule border-t border-rule">
          {visible.map((entry, index) => {
            const statusKey = entry.resolved
              ? 'answered'
              : entry.status === 'needs_follow_up'
                ? 'needs_follow_up'
                : 'unresolved';
            const meta = STATUS_META[statusKey] || STATUS_META.unresolved;
            const targetItemId =
              (entry.sourceRequirementId && itemIds.has(entry.sourceRequirementId)
                ? entry.sourceRequirementId
                : null) ||
              (entry.linkedItemId && itemIds.has(entry.linkedItemId)
                ? entry.linkedItemId
                : null);
            const displayLinkedId =
              entry.sourceRequirementId || entry.linkedItemId || null;
            const displayLinkedName =
              entry.sourceRequirement || entry.linkedItemName || null;
            const formattedTime = formatTimestamp(entry.answeredAt);

            return (
              <li
                key={`${entry.questionId || 'q'}-${entry.answeredAt || index}`}
                className="py-4 space-y-2.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    {entry.questionId && (
                      <span className="rounded bg-paper-subtle px-1.5 py-0.5 font-mono text-[11px] font-medium text-ink">
                        {entry.questionId}
                      </span>
                    )}
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ${meta.pill}`}
                    >
                      {entry.resolved ? (
                        <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                      ) : (
                        <HelpCircle className="h-3 w-3" aria-hidden="true" />
                      )}
                      <span>{meta.label}</span>
                    </span>
                    {displayLinkedId && (
                      <span className="font-mono text-[11px] text-subtle">
                        Linked: {displayLinkedId}
                        {displayLinkedName ? ` · ${displayLinkedName}` : ''}
                      </span>
                    )}
                  </div>

                  {formattedTime && (
                    <span
                      className="inline-flex items-center gap-1 font-mono text-[11px] text-subtle"
                      title={entry.answeredAt}
                    >
                      <Clock className="h-3 w-3" aria-hidden="true" />
                      <span>{formattedTime}</span>
                    </span>
                  )}
                </div>

                <div className="space-y-2">
                  <p className="text-sm font-medium leading-snug text-ink">
                    {entry.questionText}
                  </p>

                  <div
                    className={`border-l-2 pl-3 text-sm ${
                      entry.resolved ? 'border-confirmed' : 'border-unclear'
                    }`}
                  >
                    <div className="flex items-center gap-1.5 text-[11px] font-semibold tracking-[0.04em] text-muted uppercase">
                      <MessageSquare className="h-3 w-3" aria-hidden="true" />
                      <span>Client Clarification Answer</span>
                    </div>
                    <p className="mt-0.5 text-ink">“{entry.answer}”</p>
                    {entry.reason && (
                      <p className="mt-1 text-xs text-muted">{entry.reason}</p>
                    )}
                    {entry.followUpQuestion && (
                      <p className="mt-1 text-xs font-medium text-unclear">
                        Follow-up requested: {entry.followUpQuestion}
                      </p>
                    )}
                  </div>
                </div>

                {targetItemId && onSelectRequirement && (
                  <button
                    type="button"
                    onClick={() => onSelectRequirement(targetItemId)}
                    className="inline-flex items-center gap-1 text-xs font-medium text-ink underline decoration-rule-strong underline-offset-4 transition-colors hover:decoration-ink"
                  >
                    <span>View linked requirement</span>
                    <ArrowRight className="h-3 w-3" aria-hidden="true" />
                  </button>
                )}
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}
