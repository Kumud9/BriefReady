import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  Check,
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
  const [status, setStatus] = useState(initial.status || 'missing');
  const [evidence, setEvidence] = useState(initial.evidence || '');
  const [humanVerified, setHumanVerified] = useState(Boolean(initial.userConfirmed));
  const [validationNote, setValidationNote] = useState('');

  const evidenceMatchesSource = hasVerifiedSourceEvidence(
    { evidence },
    originalMessage
  );

  const handleSubmit = (event) => {
    event.preventDefault();
    const trimmedLabel = label.trim();
    const trimmedCategory = category.trim() || 'Custom Field';
    const trimmedEvidence = evidence.trim() || null;

    if (!trimmedLabel) {
      setValidationNote('Enter a field name.');
      return;
    }

    if (status === 'confirmed' && !evidenceMatchesSource && !humanVerified) {
      setValidationNote(
        'No Evidence, No Confirmation: add a verbatim quote or confirm directly.'
      );
      return;
    }

    const nextValue =
      status === 'confirmed'
        ? value.trim() || trimmedEvidence || 'Confirmed'
        : value.trim() || 'To be confirmed';

    onSave({
      ...initial,
      category: trimmedCategory,
      label: trimmedLabel,
      value: nextValue,
      summary: summary.trim(),
      status,
      evidence: trimmedEvidence,
      ambiguityFlag:
        status === 'unclear' ? initial.ambiguityFlag || 'Needs clarification' : undefined,
      source: 'user',
      userConfirmed: status === 'confirmed' ? humanVerified || evidenceMatchesSource : false,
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
          {isNew ? 'New field' : 'Edit field'}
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
            placeholder="Timeline"
            className="h-9 w-full border-b border-rule bg-transparent px-1 text-sm text-ink focus:border-ink focus:outline-none"
          />
        </label>

        <label className="block space-y-1">
          <span className="text-[11px] font-medium text-muted">Field</span>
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

      <label className="block space-y-1">
        <span className="text-[11px] font-medium text-muted">Quoted evidence</span>
        <input
          type="text"
          value={evidence}
          onChange={(event) => {
            setEvidence(event.target.value);
            if (validationNote) setValidationNote('');
          }}
          placeholder="Exact words from client message"
          className="h-9 w-full border-b border-rule bg-transparent px-1 font-mono text-xs text-ink focus:border-ink focus:outline-none"
        />
        {evidence.trim() && (
          <span
            className={`inline-block text-[11px] ${
              evidenceMatchesSource ? 'text-confirmed' : 'text-unclear'
            }`}
          >
            {evidenceMatchesSource ? 'Matched verbatim' : 'Not found verbatim'}
          </span>
        )}
      </label>

      <label className="block space-y-1">
        <span className="text-[11px] font-medium text-muted">Notes</span>
        <textarea
          rows={2}
          value={summary}
          onChange={(event) => setSummary(event.target.value)}
          className="w-full resize-y border-b border-rule bg-transparent px-1 py-1.5 text-sm text-ink focus:border-ink focus:outline-none"
        />
      </label>

      {status === 'confirmed' && !evidenceMatchesSource && (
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
          <span>{isNew ? 'Add' : 'Save'}</span>
        </button>
      </div>
    </form>
  );
}

export function ExtractedItemsTab({
  items,
  originalMessage,
  activeItemId,
  pulsedItemId = null,
  onSelectItem,
  onHoverItem,
  onUpdateItem,
  onAddItem,
  onDeleteItem,
}) {
  const [filter, setFilter] = useState('all');
  const [editingId, setEditingId] = useState(null);
  const [isAdding, setIsAdding] = useState(false);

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
            <span>Add field</span>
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
                  const hasEvidence = Boolean(item.evidence && item.evidence.trim());
                  const isResolved = item.status === 'confirmed';

                  return (
                    <article
                      key={item.id}
                      id={`extracted-${item.id}`}
                      onClick={() => hasEvidence && onSelectItem(isActive ? null : item.id)}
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
                            {item.source === 'user' && (
                              <span className="text-[10px] font-medium text-muted">
                                Edited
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

                      <div className="mt-2 flex flex-wrap items-baseline gap-x-4 gap-y-1 text-sm">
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

                        {hasEvidence ? (
                          <code className="font-mono text-[12px] text-muted">
                            “{item.evidence}”
                          </code>
                        ) : item.userConfirmed ? (
                          <span className="font-mono text-[11px] text-confirmed">
                            Verified by reviewer
                          </span>
                        ) : null}
                      </div>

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

                      {item.summary && (
                        <p className="mt-1.5 text-[13px] leading-relaxed text-muted">
                          {item.summary}
                        </p>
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
