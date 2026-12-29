import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Check,
  LocateFixed,
  Pencil,
  Plus,
  Trash2,
  X,
} from 'lucide-react';
import { hasVerifiedSourceEvidence } from '../utils/highlightEvidence.js';
import { StatusMicroIcon } from './EditorialVisuals.jsx';

const STATUS_META = {
  confirmed: {
    label: 'Confirmed',
    dot: 'bg-confirmed',
    text: 'text-confirmed',
    pill: 'bg-confirmed-bg text-confirmed',
    accentBar: 'border-l-confirmed',
    pulse: 'card-pulse-confirmed',
  },
  unclear: {
    label: 'Unclear',
    dot: 'bg-unclear',
    text: 'text-unclear',
    pill: 'bg-unclear-bg text-unclear',
    accentBar: 'border-l-unclear',
    pulse: 'card-pulse-unclear',
  },
  missing: {
    label: 'Missing',
    dot: 'bg-missing',
    text: 'text-missing',
    pill: 'bg-missing-bg text-missing',
    accentBar: 'border-l-missing',
    pulse: 'card-pulse-missing',
  },
};

const GROUP_ORDER = ['confirmed', 'unclear', 'missing'];

function ItemEditor({
  initial,
  originalMessage,
  isNew = false,
  onSave,
  onCancel,
}) {
  const [category, setCategory] = useState(initial.category || '');
  const [label, setLabel] = useState(initial.label || '');
  const [value, setValue] = useState(initial.value || 'To be confirmed');
  const [summary, setSummary] = useState(initial.summary || '');
  const [notes, setNotes] = useState(initial.notes || '');
  const [status, setStatus] = useState(initial.status || 'missing');
  const [evidence, setEvidence] = useState(initial.evidence || '');
  const [humanVerified, setHumanVerified] = useState(Boolean(initial.userConfirmed));
  const [validationNote, setValidationNote] = useState('');

  const existingQuotes = useMemo(() => {
    if (Array.isArray(initial.evidenceQuotes) && initial.evidenceQuotes.length > 0) {
      return initial.evidenceQuotes;
    }
    return initial.evidence && initial.evidence.trim() ? [initial.evidence.trim()] : [];
  }, [initial.evidenceQuotes, initial.evidence]);

  const hasClientClarification =
    Array.isArray(initial.clarificationEvidence) &&
    initial.clarificationEvidence.length > 0;

  const evidenceMatchesSource = isNew
    ? hasVerifiedSourceEvidence({ evidence }, originalMessage)
    : hasVerifiedSourceEvidence(initial, originalMessage);

  const handleSubmit = (event) => {
    event.preventDefault();
    const trimmedLabel = label.trim();
    const trimmedCategory = category.trim() || 'Custom Field';
    // Editing an existing requirement must never rewrite or fabricate its original evidence.
    const nextEvidence = isNew
      ? hasVerifiedSourceEvidence({ evidence }, originalMessage)
        ? evidence.trim()
        : null
      : initial.evidence || null;

    if (!trimmedLabel) {
      setValidationNote('Enter a requirement title.');
      return;
    }

    if (
      status === 'confirmed' &&
      !evidenceMatchesSource &&
      !hasClientClarification &&
      !humanVerified
    ) {
      setValidationNote(
        'No Evidence, No Confirmation: status cannot be Confirmed without verified original evidence, client clarification, or direct verification.'
      );
      return;
    }

    const nextValue =
      status === 'confirmed'
        ? value.trim() || nextEvidence || 'Confirmed'
        : value.trim() || 'To be confirmed';

    onSave({
      ...initial,
      category: trimmedCategory,
      label: trimmedLabel,
      value: nextValue,
      summary: summary.trim(),
      notes: notes.trim(),
      status,
      evidence: nextEvidence,
      ...(isNew
        ? { evidenceQuotes: nextEvidence ? [nextEvidence] : [] }
        : { evidenceQuotes: existingQuotes }),
      ambiguityFlag:
        status === 'unclear' ? initial.ambiguityFlag || 'Needs clarification' : undefined,
      source: 'user',
      userConfirmed:
        status === 'confirmed'
          ? humanVerified || evidenceMatchesSource || hasClientClarification
          : false,
    });
  };

  return (
    <form
      onSubmit={handleSubmit}
      onClick={(event) => event.stopPropagation()}
      className="my-2 space-y-3 border-l-2 border-ink bg-surface p-4"
    >
      <div className="flex items-center justify-between gap-2 border-b border-rule pb-2">
        <span className="text-[11px] font-semibold tracking-[0.06em] text-ink uppercase">
          {isNew ? 'Add requirement' : 'Edit requirement'}
        </span>
        <button
          type="button"
          onClick={onCancel}
          aria-label="Cancel editing"
          className="rounded p-1 text-muted hover:text-ink"
        >
          <X className="h-3.5 w-3.5" aria-hidden="true" />
        </button>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label className="block space-y-1">
          <span className="text-[11px] font-medium text-muted">Category</span>
          <input
            type="text"
            value={category}
            onChange={(event) => setCategory(event.target.value)}
            placeholder="Feature, Integration, Timeline…"
            className="h-9 w-full border-b border-rule bg-transparent px-1 text-sm text-ink focus:border-ink focus:outline-none"
          />
        </label>

        <label className="block space-y-1">
          <span className="text-[11px] font-medium text-muted">Requirement Title</span>
          <input
            type="text"
            value={label}
            onChange={(event) => {
              setLabel(event.target.value);
              if (validationNote) setValidationNote('');
            }}
            placeholder="Target Launch Date"
            className="h-9 w-full border-b border-rule bg-transparent px-1 text-sm text-ink focus:border-ink focus:outline-none"
          />
        </label>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label className="block space-y-1">
          <span className="text-[11px] font-medium text-muted">Status</span>
          <select
            value={status}
            onChange={(event) => {
              const next = event.target.value;
              setStatus(next);
              setValidationNote('');
              if (next !== 'confirmed' && !value.trim()) {
                setValue('To be confirmed');
              }
            }}
            className="h-9 w-full border-b border-rule bg-transparent px-1 text-sm text-ink focus:border-ink focus:outline-none"
          >
            <option value="confirmed">Confirmed</option>
            <option value="unclear">Unclear</option>
            <option value="missing">Missing</option>
          </select>
        </label>

        <label className="block space-y-1">
          <span className="text-[11px] font-medium text-muted">Value</span>
          <input
            type="text"
            value={value}
            onChange={(event) => setValue(event.target.value)}
            placeholder="To be confirmed"
            className="h-9 w-full border-b border-rule bg-transparent px-1 text-sm text-ink focus:border-ink focus:outline-none"
          />
        </label>
      </div>

      {isNew ? (
        <label className="block space-y-1">
          <span className="text-[11px] font-medium text-muted">
            Optional verbatim quote from original request
          </span>
          <input
            type="text"
            value={evidence}
            onChange={(event) => {
              setEvidence(event.target.value);
              if (validationNote) setValidationNote('');
            }}
            placeholder="Exact words copied from client message"
            className="h-9 w-full border-b border-rule bg-transparent px-1 font-mono text-xs text-ink focus:border-ink focus:outline-none"
          />
          {evidence.trim() && (
            <span
              className={`inline-block text-[11px] ${
                evidenceMatchesSource ? 'text-confirmed' : 'text-unclear'
              }`}
            >
              {evidenceMatchesSource
                ? 'Matched verbatim in original request'
                : 'Not found verbatim — will not be saved as original evidence'}
            </span>
          )}
        </label>
      ) : (
        <div className="space-y-1 rounded border border-rule bg-paper px-3 py-2">
          <span className="text-[11px] font-medium text-muted">
            Original request evidence (read-only)
          </span>
          {existingQuotes.length > 0 ? (
            <div className="flex flex-wrap gap-1.5">
              {existingQuotes.map((q, idx) => (
                <code
                  key={`ro-q-${idx}`}
                  className="rounded border border-rule bg-surface px-1.5 py-0.5 font-mono text-[11px] text-ink"
                >
                  “{q}”
                </code>
              ))}
            </div>
          ) : (
            <p className="font-mono text-[11px] text-subtle italic">
              None in original request
            </p>
          )}
        </div>
      )}

      <label className="block space-y-1">
        <span className="text-[11px] font-medium text-muted">Requirement Description</span>
        <textarea
          rows={2}
          value={summary}
          onChange={(event) => setSummary(event.target.value)}
          placeholder="Describe what is required…"
          className="w-full resize-y border-b border-rule bg-transparent px-1 py-1.5 text-sm text-ink focus:border-ink focus:outline-none"
        />
      </label>

      <label className="block space-y-1">
        <span className="text-[11px] font-medium text-muted">Notes (reviewer annotations)</span>
        <textarea
          rows={2}
          value={notes}
          onChange={(event) => setNotes(event.target.value)}
          placeholder="Optional internal notes or review comments…"
          className="w-full resize-y border-b border-rule bg-transparent px-1 py-1.5 text-sm text-ink focus:border-ink focus:outline-none"
        />
      </label>

      {status === 'confirmed' && !evidenceMatchesSource && !hasClientClarification && (
        <label className="flex items-start gap-2 bg-unclear-bg px-3 py-2 text-xs text-unclear">
          <input
            type="checkbox"
            checked={humanVerified}
            onChange={(event) => {
              setHumanVerified(event.target.checked);
              if (validationNote) setValidationNote('');
            }}
            className="mt-0.5 accent-[#92400E]"
          />
          <span>Verified directly with client.</span>
        </label>
      )}

      {validationNote && (
        <p className="bg-missing-bg px-3 py-2 text-xs text-missing">{validationNote}</p>
      )}

      <div className="flex items-center justify-end gap-2 pt-1">
        <button
          type="button"
          onClick={onCancel}
          className="inline-flex h-8 items-center px-3 text-xs font-medium text-muted hover:text-ink"
        >
          Cancel
        </button>
        <button
          type="submit"
          className="inline-flex h-8 items-center gap-1.5 rounded-md bg-ink px-3.5 text-xs font-medium text-white hover:bg-[#2E2A27]"
        >
          <Check className="h-3.5 w-3.5" aria-hidden="true" />
          <span>{isNew ? 'Add requirement' : 'Save'}</span>
        </button>
      </div>
    </form>
  );
}

export function ExtractedItemsTab({
  items,
  questions = [],
  clarificationHistory = [],
  resolvedClarifications = [],
  originalMessage,
  activeFilter,
  onFilterChange,
  activeItemId,
  pulsedItemId = null,
  onSelectItem,
  onLocateEvidence,
  onHoverItem,
  onUpdateItem,
  onAddItem,
  onDeleteItem,
  onAcceptBackendUpdate,
  onDismissConflict,
  onOpenQuestionForItem,
}) {
  const [internalFilter, setInternalFilter] = useState('all');
  const [editingId, setEditingId] = useState(null);
  const [isAdding, setIsAdding] = useState(false);

  const filter = activeFilter ?? internalFilter;
  const setFilter = (nextFilter) => {
    setInternalFilter(nextFilter);
    if (onFilterChange) {
      onFilterChange(nextFilter);
    }
  };

  const counts = useMemo(() => {
    const result = { all: items.length, confirmed: 0, unclear: 0, missing: 0 };
    for (const item of items) {
      if (result[item.status] !== undefined) result[item.status] += 1;
    }
    return result;
  }, [items]);

  const grouped = useMemo(() => {
    const visibleStatuses = filter === 'all' ? GROUP_ORDER : [filter];
    return visibleStatuses
      .map((status) => ({
        status,
        meta: STATUS_META[status],
        entries: items.filter((item) => item.status === status),
      }))
      .filter((group) => group.entries.length > 0);
  }, [items, filter]);

  return (
    <div className="animate-fade-in space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div
          className="flex flex-wrap items-center gap-x-4 gap-y-1.5"
          role="group"
          aria-label="Filter items by status"
        >
          {[
            { key: 'all', label: 'All' },
            { key: 'confirmed', label: 'Confirmed' },
            { key: 'unclear', label: 'Unclear' },
            { key: 'missing', label: 'Missing' },
          ].map((option) => {
            const isSelected = filter === option.key;
            const dotColor = option.key !== 'all' ? STATUS_META[option.key].dot : null;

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
                {dotColor && (
                  <span className={`h-1.5 w-1.5 rounded-full ${dotColor}`} aria-hidden="true" />
                )}
                <span>{option.label}</span>
                <span className="font-mono text-[11px] text-subtle tabular-nums">
                  {counts[option.key]}
                </span>
              </button>
            );
          })}
        </div>

        {!isAdding && (
          <button
            type="button"
            onClick={() => {
              setIsAdding(true);
              setEditingId(null);
            }}
            className="inline-flex h-7 items-center gap-1 text-xs font-medium text-muted transition-colors hover:text-ink"
          >
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Add requirement</span>
          </button>
        )}
      </div>

      {isAdding && (
        <ItemEditor
          initial={{
            category: '',
            label: '',
            value: 'To be confirmed',
            summary: '',
            status: 'missing',
            evidence: '',
          }}
          originalMessage={originalMessage}
          isNew
          onSave={(draft) => {
            onAddItem(draft);
            setIsAdding(false);
          }}
          onCancel={() => setIsAdding(false)}
        />
      )}

      {items.length === 0 ? (
        <p className="border-t border-rule py-8 text-sm text-muted">No brief items yet.</p>
      ) : (
        <div className="space-y-8">
          {grouped.map((group) => (
            <section key={group.status} aria-label={`${group.meta.label} items`}>
              <div className="flex items-center gap-2 border-b border-rule pb-2">
                <StatusMicroIcon
                  status={group.status}
                  className={`h-3.5 w-3.5 ${group.meta.text}`}
                />
                <h3 className="font-sans text-[11px] font-semibold tracking-[0.06em] text-muted uppercase">
                  {group.meta.label}
                </h3>
                <span className="font-mono text-[11px] text-subtle tabular-nums">
                  {group.entries.length}
                </span>
              </div>

              <div className="divide-y divide-rule">
                {group.entries.map((item) => {
                  if (editingId === item.id) {
                    return (
                      <ItemEditor
                        key={item.id}
                        initial={item}
                        originalMessage={originalMessage}
                        onSave={(updated) => {
                          onUpdateItem(item.id, updated);
                          setEditingId(null);
                        }}
                        onCancel={() => setEditingId(null)}
                      />
                    );
                  }

                  const meta = STATUS_META[item.status] || STATUS_META.unclear;
                  const isActive = item.id === activeItemId;
                  const isPulsed = item.id === pulsedItemId;
                  const quotes =
                    Array.isArray(item.evidenceQuotes) && item.evidenceQuotes.length > 0
                      ? item.evidenceQuotes
                      : item.evidence && item.evidence.trim()
                        ? [item.evidence.trim()]
                        : [];
                  const hasEvidence = quotes.length > 0;
                  const isResolved = item.status === 'confirmed';

                  const relatedOpenQuestions = questions.filter(
                    (q) =>
                      q.linkedItemId === item.id ||
                      (item.sourceRequirementId &&
                        q.linkedItemId === item.sourceRequirementId) ||
                      q.sourceRequirementId === item.id
                  );

                  const historySource =
                    clarificationHistory.length > 0
                      ? clarificationHistory
                      : resolvedClarifications;
                  const relatedHistory = historySource.filter(
                    (h) =>
                      h.linkedItemId === item.id ||
                      h.sourceRequirementId === item.id ||
                      h.linkedRequirementId === item.id
                  );

                  const directClarifications = Array.isArray(item.clarificationEvidence)
                    ? item.clarificationEvidence
                    : [];

                  // Merge direct clarification_evidence with any session history records
                  // not already represented, keeping original quotes strictly separate.
                  const mergedClarificationEntries = [];
                  const seenClarificationKeys = new Set();
                  for (const ce of directClarifications) {
                    const key = `${ce.questionId || ''}:${(ce.answer || '').trim().toLowerCase()}`;
                    seenClarificationKeys.add(key);
                    mergedClarificationEntries.push({
                      questionId: ce.questionId || null,
                      questionText: ce.question || '',
                      answer: ce.answer || '',
                      resolved: true,
                      status: 'answered',
                      answeredAt: ce.answeredAt || null,
                    });
                  }
                  for (const h of relatedHistory) {
                    const key = `${h.questionId || ''}:${(h.answer || '').trim().toLowerCase()}`;
                    if (seenClarificationKeys.has(key)) continue;
                    seenClarificationKeys.add(key);
                    mergedClarificationEntries.push(h);
                  }

                  const hasClientClarification = mergedClarificationEntries.some(
                    (entry) => entry.resolved
                  );
                  const latestPendingFollowUp = relatedHistory.find(
                    (h) => !h.resolved && h.status === 'needs_follow_up'
                  );

                  let resolutionLabel = 'Confirmed in original request';
                  if (item.status === 'confirmed') {
                    if (hasClientClarification && hasEvidence) {
                      resolutionLabel = 'Confirmed (original quote + client clarification)';
                    } else if (hasClientClarification) {
                      resolutionLabel = 'Confirmed via client clarification';
                    } else if (item.userConfirmed && !hasEvidence) {
                      resolutionLabel = 'Verified by reviewer';
                    }
                  } else if (item.status === 'unclear') {
                    resolutionLabel = latestPendingFollowUp
                      ? 'Needs follow-up'
                      : 'Awaiting clarification';
                  } else {
                    resolutionLabel = latestPendingFollowUp
                      ? 'Needs follow-up'
                      : 'Missing from original request';
                  }

                  const fallbackQuestionText =
                    relatedOpenQuestions.length === 0 && mergedClarificationEntries.length === 0
                      ? item.suggestedQuestion || item.clarificationQuestion || null
                      : null;

                  const hasOpenQuestion =
                    item.status !== 'confirmed' && relatedOpenQuestions.length > 0;

                  const handleLocateClick = (event) => {
                    if (event) event.stopPropagation();
                    if (!hasEvidence) return;
                    if (onLocateEvidence) {
                      onLocateEvidence(item.id);
                    } else {
                      onSelectItem(isActive ? null : item.id);
                    }
                  };

                  return (
                    <article
                      key={item.id}
                      id={`extracted-${item.id}`}
                      onClick={() => hasEvidence && handleLocateClick()}
                      onMouseEnter={() => hasEvidence && onHoverItem(item.id)}
                      onMouseLeave={() => hasEvidence && onHoverItem(null)}
                      className={`group border-l-2 py-4 pl-4 pr-1 transition-colors duration-200 ${
                        isActive ? meta.accentBar : 'border-l-transparent hover:border-l-rule-strong'
                      } ${isPulsed ? meta.pulse : ''} ${hasEvidence ? 'cursor-pointer' : ''}`}
                    >
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0 flex-1">
                          <div className="flex flex-wrap items-baseline gap-2">
                            <span className="font-sans text-[11px] font-medium tracking-[0.04em] text-subtle uppercase">
                              {item.category}
                            </span>
                            {(item.manuallyEdited || (item.source === 'user' && !item.manuallyAdded)) && (
                              <span className="rounded bg-paper-subtle px-1.5 py-0.5 text-[10px] font-medium text-ink">
                                Manually edited
                              </span>
                            )}
                            {item.manuallyAdded && (
                              <span className="rounded bg-paper-subtle px-1.5 py-0.5 text-[10px] font-medium text-ink">
                                Added
                              </span>
                            )}
                            {hasClientClarification && (
                              <span className="text-[10px] font-medium text-confirmed">
                                Clarified
                              </span>
                            )}
                          </div>
                          <h4 className="mt-0.5 font-sans text-[15px] font-medium leading-snug text-ink">
                            {item.label}
                          </h4>
                        </div>

                        <div className="flex shrink-0 items-center gap-1.5">
                          <span
                            className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ${meta.pill}`}
                          >
                            <StatusMicroIcon status={item.status} className="h-3 w-3" />
                            {meta.label}
                          </span>
                          <button
                            type="button"
                            onClick={(event) => {
                              event.stopPropagation();
                              setEditingId(item.id);
                              setIsAdding(false);
                            }}
                            aria-label={`Edit ${item.label}`}
                            className="inline-flex h-7 w-7 items-center justify-center rounded text-subtle opacity-100 transition-opacity hover:text-ink sm:opacity-0 sm:group-focus-within:opacity-100 sm:group-hover:opacity-100"
                          >
                            <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                          </button>
                          <button
                            type="button"
                            onClick={(event) => {
                              event.stopPropagation();
                              onDeleteItem(item.id);
                            }}
                            aria-label={`Remove ${item.label}`}
                            className="inline-flex h-7 w-7 items-center justify-center rounded text-subtle opacity-100 transition-opacity hover:text-missing sm:opacity-0 sm:group-focus-within:opacity-100 sm:group-hover:opacity-100"
                          >
                            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                          </button>
                        </div>
                      </div>

                      <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
                        <span
                          className={
                            isResolved
                              ? 'font-medium text-confirmed'
                              : 'font-mono text-[12px] text-missing italic'
                          }
                        >
                          {isResolved
                            ? item.value || item.evidence || 'Confirmed'
                            : item.value || 'To be confirmed'}
                        </span>
                        <span className="text-rule-strong">·</span>
                        <span className="text-[11px] text-subtle">
                          Resolution: <span className="font-medium text-muted">{resolutionLabel}</span>
                        </span>
                      </div>

                      {item.summary && (
                        <p className="mt-2 text-[13px] leading-relaxed text-muted">
                          {item.summary}
                        </p>
                      )}

                      {item.notes && (
                        <p className="mt-1.5 rounded bg-paper-subtle px-2.5 py-1.5 text-xs text-ink">
                          <span className="font-medium text-muted">Note:</span> {item.notes}
                        </p>
                      )}

                      {item.hasConflict && item.conflictInfo && (
                        <div
                          onClick={(event) => event.stopPropagation()}
                          className="mt-2.5 space-y-2 rounded border border-unclear-border bg-unclear-bg p-3 text-xs"
                        >
                          <div className="flex items-center gap-1.5 font-medium text-unclear">
                            <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                            <span>
                              Clarification updated this requirement ({item.conflictInfo.conflictingFields.join(', ')}) — your manual edit was preserved.
                            </span>
                          </div>
                          {item.conflictInfo.backendSummary && (
                            <p className="text-muted">
                              <span className="font-medium text-ink">Backend update:</span>{' '}
                              {item.conflictInfo.backendSummary}{' '}
                              <span className="font-mono text-[11px]">
                                ({item.conflictInfo.backendStatus})
                              </span>
                            </p>
                          )}
                          <div className="flex flex-wrap items-center gap-2 pt-0.5">
                            {onDismissConflict && (
                              <button
                                type="button"
                                onClick={() => onDismissConflict(item.id)}
                                className="rounded border border-rule-strong bg-surface px-2.5 py-1 text-[11px] font-medium text-ink hover:border-ink"
                              >
                                Keep my edit
                              </button>
                            )}
                            {onAcceptBackendUpdate && (
                              <button
                                type="button"
                                onClick={() => onAcceptBackendUpdate(item.id)}
                                className="rounded bg-ink px-2.5 py-1 text-[11px] font-medium text-white hover:bg-[#2E2A27]"
                              >
                                Accept backend update
                              </button>
                            )}
                          </div>
                        </div>
                      )}

                      {item.downgradedFromConfirmed && (
                        <p className="mt-1.5 inline-flex items-center gap-1.5 text-[11px] text-unclear">
                          <AlertTriangle className="h-3 w-3 shrink-0" aria-hidden="true" />
                          <span>Unverified quote — downgraded from Confirmed.</span>
                        </p>
                      )}

                      {item.status === 'unclear' && item.ambiguityFlag && (
                        <p className="mt-1.5 inline-flex items-center gap-1.5 text-[12px] text-unclear">
                          <AlertTriangle className="h-3 w-3 shrink-0" aria-hidden="true" />
                          <span>{item.ambiguityFlag}</span>
                        </p>
                      )}

                      {/* Original Request Evidence (strictly separated from client clarification answers) */}
                      <div className="mt-2.5 flex flex-wrap items-center gap-x-2.5 gap-y-1.5 text-xs">
                        <span className="text-[11px] font-semibold tracking-[0.03em] text-subtle uppercase">
                          Original quote:
                        </span>
                        {hasEvidence ? (
                          <>
                            {quotes.map((quote, qIndex) => (
                              <button
                                key={`${item.id}-q-${qIndex}`}
                                type="button"
                                onClick={handleLocateClick}
                                title="Locate quotation in original client message"
                                className="inline-flex items-center gap-1 rounded border border-rule bg-surface px-1.5 py-0.5 font-mono text-[11px] text-ink transition-colors hover:border-ink"
                              >
                                <span>“{quote}”</span>
                                <LocateFixed className="h-2.5 w-2.5 text-subtle" aria-hidden="true" />
                              </button>
                            ))}
                          </>
                        ) : item.userConfirmed ? (
                          <span className="font-mono text-[11px] text-confirmed">
                            Verified directly by reviewer
                          </span>
                        ) : (
                          <span className="font-mono text-[11px] text-subtle italic">
                            None in original request
                          </span>
                        )}
                      </div>

                      {/* Clarification Traceability (related questions & client answers) */}
                      {(mergedClarificationEntries.length > 0 ||
                        relatedOpenQuestions.length > 0 ||
                        fallbackQuestionText) && (
                        <div className="mt-3 space-y-2 border-l-2 border-rule-strong pl-3 text-xs">
                          {mergedClarificationEntries.map((ce, idx) => (
                            <div key={`${item.id}-ce-${idx}`} className="space-y-0.5">
                              {ce.questionText && (
                                <p className="text-muted">
                                  <span className="font-mono text-[10px] font-medium text-subtle">
                                    {ce.questionId ? `[${ce.questionId}] ` : ''}
                                  </span>
                                  <span className="font-medium text-ink">Question:</span>{' '}
                                  {ce.questionText}
                                </p>
                              )}
                              <p className={ce.resolved ? 'text-confirmed' : 'text-unclear'}>
                                <span className="font-medium">Client answer:</span> “{ce.answer}”
                                <span className="mx-1.5 text-subtle">·</span>
                                <span className="text-[11px]">
                                  {ce.resolved
                                    ? 'Resolved'
                                    : ce.status === 'needs_follow_up'
                                      ? 'Needs follow-up'
                                      : 'Unresolved'}
                                </span>
                              </p>
                            </div>
                          ))}

                          {relatedOpenQuestions.map((q) => (
                            <div key={`${item.id}-oq-${q.id}`} className="space-y-0.5">
                              <p className="text-muted">
                                <span className="font-mono text-[10px] font-medium text-subtle">
                                  [{q.id} · {q.priority}]
                                </span>{' '}
                                <span className="font-medium text-ink">Pending question:</span>{' '}
                                {q.question}
                              </p>
                            </div>
                          ))}

                          {fallbackQuestionText && (
                            <p className="text-muted">
                              <span className="font-medium text-ink">Suggested question:</span>{' '}
                              {fallbackQuestionText}
                            </p>
                          )}

                          {hasOpenQuestion && onOpenQuestionForItem && (
                            <button
                              type="button"
                              onClick={(event) => {
                                event.stopPropagation();
                                onOpenQuestionForItem(item);
                              }}
                              className="inline-flex items-center gap-1 text-xs font-medium text-ink underline decoration-rule-strong underline-offset-4 transition-colors hover:decoration-ink"
                            >
                              <span>Answer clarification question</span>
                              <ArrowRight className="h-3 w-3" aria-hidden="true" />
                            </button>
                          )}
                        </div>
                      )}
                    </article>
                  );
                })}
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
