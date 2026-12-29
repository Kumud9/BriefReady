import React, { useMemo, useState } from 'react';
import { ArrowRight, Check, HelpCircle, Pencil, Plus, Trash2, X } from 'lucide-react';

const SECTION_ORDER = [
  'deliverables',
  'functional_requirements',
  'acceptance_criteria',
  'technical_constraints',
  'pending_decisions',
];

const SECTION_META = {
  deliverables: {
    heading: 'Deliverables',
    subtitle: 'Confirmed project outputs',
  },
  functional_requirements: {
    heading: 'Functional Requirements',
    subtitle: 'Confirmed features, integrations, and design scope',
  },
  acceptance_criteria: {
    heading: 'Acceptance Criteria (Proposed)',
    subtitle: 'Testable checks derived from confirmed scope — review before locking',
  },
  technical_constraints: {
    heading: 'Technical Constraints',
    subtitle: 'Confirmed technologies and operational constraints',
  },
  pending_decisions: {
    heading: 'Pending Decisions',
    subtitle: 'Unresolved items and missing information awaiting client clarification',
  },
};

function resolveEntrySection(entry) {
  if (entry.checklistSection && SECTION_META[entry.checklistSection]) {
    return entry.checklistSection;
  }
  if (entry.kind === 'acceptance') return 'acceptance_criteria';
  const raw = (entry.rawCategory || entry.category || '').toLowerCase();
  if (raw === 'technology' || raw === 'constraint') return 'technical_constraints';
  if (raw === 'feature' || raw === 'integration' || raw === 'design') {
    return 'functional_requirements';
  }
  return 'deliverables';
}

export function DeliverablesChecklistTab({
  checklist,
  pendingItems = [],
  questions = [],
  onOpenQuestion,
  onToggleItem,
  onUpdateItem,
  onAddItem,
  onDeleteItem,
}) {
  const [newText, setNewText] = useState('');
  const [newKind, setNewKind] = useState('deliverable');
  const [newNotes, setNewNotes] = useState('');
  const [filter, setFilter] = useState('all');
  const [editingId, setEditingId] = useState(null);
  const [editingText, setEditingText] = useState('');
  const [editingKind, setEditingKind] = useState('deliverable');
  const [editingNotes, setEditingNotes] = useState('');

  const completedCount = checklist.filter((item) => item.done).length;
  const totalCount = checklist.length;
  const percent = totalCount > 0 ? Math.round((completedCount / totalCount) * 100) : 0;

  const pendingDecisions = useMemo(() => {
    const unresolvedItems = pendingItems.filter(
      (item) => item.status === 'unclear' || item.status === 'missing'
    );
    return unresolvedItems.map((item) => {
      const linkedQ = questions.find(
        (q) =>
          q.linkedItemId === item.id ||
          (item.sourceRequirementId && q.linkedItemId === item.sourceRequirementId) ||
          q.sourceRequirementId === item.id
      );
      return {
        id: `pending-${item.id}`,
        text: item.label,
        description: item.ambiguityFlag || item.summary,
        category: item.status === 'unclear' ? 'Unclear Requirement' : 'Missing Decision',
        questionId: linkedQ?.id || null,
        questionText: linkedQ?.question || item.suggestedQuestion || item.clarificationQuestion || null,
      };
    });
  }, [pendingItems, questions]);

  const counts = useMemo(() => {
    const summary = {
      all: checklist.length + pendingDecisions.length,
      deliverables: 0,
      functional_requirements: 0,
      acceptance_criteria: 0,
      technical_constraints: 0,
      pending_decisions: pendingDecisions.length,
    };
    for (const entry of checklist) {
      const sec = resolveEntrySection(entry);
      if (summary[sec] !== undefined) summary[sec] += 1;
    }
    return summary;
  }, [checklist, pendingDecisions.length]);

  const grouped = useMemo(() => {
    const visibleSections = filter === 'all' ? SECTION_ORDER : [filter];
    return visibleSections
      .map((section) => ({
        section,
        meta: SECTION_META[section],
        entries:
          section === 'pending_decisions'
            ? pendingDecisions
            : checklist.filter((entry) => resolveEntrySection(entry) === section),
      }))
      .filter((group) => group.entries.length > 0);
  }, [checklist, pendingDecisions, filter]);

  const startEditing = (entry) => {
    setEditingId(entry.id);
    setEditingText(entry.text);
    setEditingKind(entry.kind || 'deliverable');
    setEditingNotes(entry.notes || '');
  };

  const commitEdit = () => {
    const trimmed = editingText.trim();
    if (editingId && trimmed) {
      onUpdateItem(editingId, {
        text: trimmed,
        kind: editingKind,
        notes: editingNotes.trim(),
      });
    }
    setEditingId(null);
    setEditingText('');
    setEditingNotes('');
  };

  const cancelEdit = () => {
    setEditingId(null);
    setEditingText('');
    setEditingNotes('');
  };

  const handleAdd = (event) => {
    event.preventDefault();
    const trimmed = newText.trim();
    if (!trimmed) return;
    onAddItem(trimmed, newKind, newNotes.trim());
    setNewText('');
    setNewNotes('');
  };

  return (
    <div className="animate-fade-in space-y-6">
      <div className="space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div
            className="flex flex-wrap items-center gap-x-3.5 gap-y-1.5"
            role="group"
            aria-label="Filter checklist by category"
          >
            {[
              { key: 'all', label: 'All' },
              { key: 'deliverables', label: 'Deliverables' },
              { key: 'functional_requirements', label: 'Functional' },
              { key: 'acceptance_criteria', label: 'Acceptance' },
              { key: 'technical_constraints', label: 'Constraints' },
              { key: 'pending_decisions', label: 'Pending' },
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

          <span className="font-mono text-[11px] text-muted tabular-nums">
            {completedCount} / {totalCount} ({percent}%)
          </span>
        </div>

        <div className="h-[2px] w-full overflow-hidden rounded-full bg-rule">
          <div
            className="h-full rounded-full bg-confirmed transition-all duration-300 ease-out"
            style={{ width: `${percent}%` }}
          />
        </div>
      </div>

      {grouped.length === 0 ? (
        <p className="border-t border-rule py-8 text-sm text-muted">No items yet.</p>
      ) : (
        <div className="space-y-7">
          {grouped.map((group) => (
            <section key={group.section} aria-label={group.meta.heading}>
              <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-rule pb-2">
                <div>
                  <h3 className="font-sans text-[11px] font-semibold tracking-[0.06em] text-muted uppercase">
                    {group.meta.heading}
                  </h3>
                  <p className="text-[11px] text-subtle">{group.meta.subtitle}</p>
                </div>
                <span className="font-mono text-[11px] text-subtle tabular-nums">
                  {group.section === 'pending_decisions'
                    ? `${group.entries.length} open`
                    : `${group.entries.filter((e) => e.done).length}/${group.entries.length}`}
                </span>
              </div>

              {group.section === 'pending_decisions' ? (
                <ul className="divide-y divide-rule">
                  {group.entries.map((entry) => (
                    <li
                      key={entry.id}
                      className="flex items-start justify-between gap-3 py-3.5"
                    >
                      <div className="flex items-start gap-2.5 min-w-0 flex-1">
                        <HelpCircle className="mt-0.5 h-4 w-4 shrink-0 text-unclear" aria-hidden="true" />
                        <div className="space-y-0.5 min-w-0 flex-1">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-sm font-medium text-ink">{entry.text}</span>
                            <span className="rounded bg-unclear-bg px-1.5 py-0.5 text-[10px] font-medium text-unclear">
                              {entry.category}
                            </span>
                          </div>
                          {entry.description && (
                            <p className="text-xs text-muted">{entry.description}</p>
                          )}
                          {entry.questionText && (
                            <p className="text-xs text-ink">
                              Question: {entry.questionText}
                            </p>
                          )}
                        </div>
                      </div>
                      {onOpenQuestion && entry.questionId && (
                        <button
                          type="button"
                          onClick={() => onOpenQuestion(entry.questionId)}
                          className="inline-flex shrink-0 items-center gap-1 text-xs font-medium text-ink underline decoration-rule-strong underline-offset-4 hover:decoration-ink"
                        >
                          <span>Clarify</span>
                          <ArrowRight className="h-3 w-3" aria-hidden="true" />
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              ) : (
                <ul className="divide-y divide-rule">
                  {group.entries.map((entry) => {
                    const isEditing = editingId === entry.id;
                    const isAcceptance = group.section === 'acceptance_criteria';
                    const isProposedCriterion =
                      isAcceptance && entry.confirmationStatus !== 'reviewed' && !entry.done;

                    return (
                      <li
                        key={entry.id}
                        className="group flex items-start gap-3 py-3.5"
                      >
                        <button
                          type="button"
                          role="checkbox"
                          aria-checked={entry.done}
                          aria-label={entry.text}
                          onClick={() => onToggleItem(entry.id)}
                          className={`mt-0.5 flex h-[18px] w-[18px] shrink-0 items-center justify-center rounded-[4px] border transition-all duration-200 active:scale-90 ${
                            entry.done
                              ? 'border-confirmed bg-confirmed text-white'
                              : 'border-rule-strong bg-surface hover:border-ink'
                          }`}
                        >
                          {entry.done && (
                            <svg
                              viewBox="0 0 16 16"
                              fill="none"
                              aria-hidden="true"
                              className="h-3 w-3"
                            >
                              <path
                                d="M3.25 8.5L6.5 11.75L12.75 4.75"
                                stroke="currentColor"
                                strokeWidth="2.2"
                                strokeLinecap="round"
                                strokeLinejoin="round"
                                className="animate-check-draw"
                              />
                            </svg>
                          )}
                        </button>

                        <div className="min-w-0 flex-1">
                          {isEditing ? (
                            <div className="space-y-2">
                              <div className="flex flex-wrap items-center gap-2">
                                <select
                                  value={editingKind}
                                  onChange={(event) => setEditingKind(event.target.value)}
                                  aria-label="Edit checklist item type"
                                  className="h-8 border-b border-ink bg-transparent pr-2 text-xs font-medium text-ink focus:outline-none"
                                >
                                  <option value="deliverable">Deliverable</option>
                                  <option value="acceptance">Acceptance</option>
                                </select>
                                <input
                                  type="text"
                                  value={editingText}
                                  onChange={(event) => setEditingText(event.target.value)}
                                  onKeyDown={(event) => {
                                    if (event.key === 'Enter') {
                                      event.preventDefault();
                                      commitEdit();
                                    } else if (event.key === 'Escape') {
                                      cancelEdit();
                                    }
                                  }}
                                  autoFocus
                                  className="h-8 w-full min-w-0 flex-1 border-b border-ink bg-transparent px-1 text-sm text-ink focus:outline-none sm:w-auto sm:min-w-[180px]"
                                />
                                <button
                                  type="button"
                                  onClick={commitEdit}
                                  aria-label="Save item"
                                  className="inline-flex h-7 w-7 items-center justify-center rounded text-confirmed hover:bg-paper-subtle"
                                >
                                  <Check className="h-3.5 w-3.5" aria-hidden="true" />
                                </button>
                                <button
                                  type="button"
                                  onClick={cancelEdit}
                                  aria-label="Cancel edit"
                                  className="inline-flex h-7 w-7 items-center justify-center rounded text-muted hover:bg-paper-subtle hover:text-ink"
                                >
                                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                                </button>
                              </div>
                              <input
                                type="text"
                                value={editingNotes}
                                onChange={(event) => setEditingNotes(event.target.value)}
                                placeholder="Optional note…"
                                aria-label="Checklist item notes"
                                className="h-7 w-full border-b border-rule bg-transparent px-1 text-xs text-muted focus:border-ink focus:text-ink focus:outline-none"
                              />
                            </div>
                          ) : (
                            <div className="space-y-1">
                              <div
                                className={`flex flex-wrap items-baseline gap-2 transition-opacity duration-300 ease-out ${
                                  entry.done ? 'opacity-60' : 'opacity-100'
                                }`}
                              >
                                <span
                                  onDoubleClick={() => startEditing(entry)}
                                  data-done={entry.done ? 'true' : 'false'}
                                  className={`checklist-strike text-sm leading-relaxed ${
                                    entry.done ? 'text-muted' : 'text-ink'
                                  }`}
                                >
                                  {entry.text}
                                </span>
                                {entry.category && (
                                  <span className="rounded bg-paper-subtle px-1.5 py-0.5 text-[10px] font-medium text-muted">
                                    {entry.category}
                                  </span>
                                )}
                                {isProposedCriterion && (
                                  <span className="rounded bg-unclear-bg px-1.5 py-0.5 font-mono text-[10px] font-medium text-unclear">
                                    Proposed · Review needed
                                  </span>
                                )}
                                {isAcceptance && !isProposedCriterion && (
                                  <span className="rounded bg-confirmed-bg px-1.5 py-0.5 font-mono text-[10px] font-medium text-confirmed">
                                    Reviewed
                                  </span>
                                )}
                                {entry.manuallyEdited && (
                                  <span className="rounded bg-paper-subtle px-1.5 py-0.5 text-[10px] font-medium text-ink">
                                    Edited
                                  </span>
                                )}
                                {entry.manuallyAdded && (
                                  <span className="rounded bg-paper-subtle px-1.5 py-0.5 text-[10px] font-medium text-ink">
                                    Added
                                  </span>
                                )}
                              </div>
                              {entry.requirementName && isAcceptance && (
                                <p className="text-[11px] text-subtle">
                                  Derived from confirmed requirement: {entry.requirementName}
                                </p>
                              )}
                              {entry.notes && (
                                <p className="text-xs text-muted">
                                  <span className="font-medium">Note:</span> {entry.notes}
                                </p>
                              )}
                            </div>
                          )}
                        </div>

                        {!isEditing && (
                          <div className="flex shrink-0 items-center gap-1 opacity-100 transition-opacity sm:opacity-0 sm:group-focus-within:opacity-100 sm:group-hover:opacity-100">
                            <button
                              type="button"
                              onClick={() => startEditing(entry)}
                              aria-label={`Edit "${entry.text}"`}
                              className="inline-flex h-7 w-7 items-center justify-center rounded text-subtle transition-colors hover:text-ink"
                            >
                              <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                            </button>
                            <button
                              type="button"
                              onClick={() => onDeleteItem(entry.id)}
                              aria-label={`Delete "${entry.text}"`}
                              className="inline-flex h-7 w-7 items-center justify-center rounded text-subtle transition-colors hover:text-missing"
                            >
                              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                            </button>
                          </div>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}
            </section>
          ))}
        </div>
      )}

      <form
        onSubmit={handleAdd}
        className="space-y-2 border-t border-rule pt-4"
      >
        <div className="flex flex-wrap items-center gap-3 sm:flex-nowrap">
          <select
            value={newKind}
            onChange={(event) => setNewKind(event.target.value)}
            aria-label="Checklist item type"
            className="h-9 border-b border-rule bg-transparent pr-2 text-xs font-medium text-muted focus:border-ink focus:text-ink focus:outline-none"
          >
            <option value="deliverable">Deliverable</option>
            <option value="acceptance">Acceptance</option>
          </select>
          <input
            type="text"
            value={newText}
            onChange={(event) => setNewText(event.target.value)}
            placeholder={
              newKind === 'acceptance' ? 'Add acceptance criterion…' : 'Add deliverable…'
            }
            aria-label="New checklist item"
            className="h-9 w-full min-w-0 flex-1 border-b border-rule bg-transparent px-1 text-sm text-ink placeholder:text-subtle transition-colors focus:border-ink focus:outline-none sm:w-auto sm:min-w-[180px]"
          />
          <button
            type="submit"
            disabled={!newText.trim()}
            className="inline-flex h-8 shrink-0 items-center gap-1 rounded-md bg-ink px-3 text-xs font-medium text-white transition-colors hover:bg-[#2E2A27] disabled:bg-ink/30"
          >
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Add</span>
          </button>
        </div>
        <input
          type="text"
          value={newNotes}
          onChange={(event) => setNewNotes(event.target.value)}
          placeholder="Optional note for this item…"
          aria-label="New checklist item note"
          className="h-7 w-full border-b border-rule bg-transparent px-1 text-xs text-muted placeholder:text-subtle focus:border-ink focus:text-ink focus:outline-none"
        />
      </form>
    </div>
  );
}
