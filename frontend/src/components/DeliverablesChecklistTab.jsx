import React, { useMemo, useState } from 'react';
import { Check, Pencil, Plus, Trash2, X } from 'lucide-react';

const KIND_META = {
  deliverable: {
    heading: 'Deliverables',
  },
  acceptance: {
    heading: 'Acceptance Criteria',
  },
};

export function DeliverablesChecklistTab({
  checklist,
  onToggleItem,
  onUpdateItem,
  onAddItem,
  onDeleteItem,
}) {
  const [newText, setNewText] = useState('');
  const [newKind, setNewKind] = useState('deliverable');
  const [filter, setFilter] = useState('all');
  const [editingId, setEditingId] = useState(null);
  const [editingText, setEditingText] = useState('');

  const completedCount = checklist.filter((item) => item.done).length;
  const totalCount = checklist.length;
  const percent = totalCount > 0 ? Math.round((completedCount / totalCount) * 100) : 0;

  const counts = useMemo(
    () => ({
      all: checklist.length,
      deliverable: checklist.filter((c) => (c.kind || 'deliverable') === 'deliverable').length,
      acceptance: checklist.filter((c) => c.kind === 'acceptance').length,
    }),
    [checklist]
  );

  const grouped = useMemo(() => {
    const kinds = filter === 'all' ? ['deliverable', 'acceptance'] : [filter];
    return kinds
      .map((kind) => ({
        kind,
        meta: KIND_META[kind],
        entries: checklist.filter((entry) => (entry.kind || 'deliverable') === kind),
      }))
      .filter((group) => group.entries.length > 0);
  }, [checklist, filter]);

  const startEditing = (entry) => {
    setEditingId(entry.id);
    setEditingText(entry.text);
  };

  const commitEdit = () => {
    const trimmed = editingText.trim();
    if (editingId && trimmed) {
      onUpdateItem(editingId, trimmed);
    }
    setEditingId(null);
    setEditingText('');
  };

  const cancelEdit = () => {
    setEditingId(null);
    setEditingText('');
  };

  const handleAdd = (event) => {
    event.preventDefault();
    const trimmed = newText.trim();
    if (!trimmed) return;
    onAddItem(trimmed, newKind);
    setNewText('');
  };

  return (
    <div className="animate-fade-in space-y-6">
      <div className="space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div
            className="flex flex-wrap items-center gap-x-4 gap-y-1.5"
            role="group"
            aria-label="Filter checklist by type"
          >
            {[
              { key: 'all', label: 'All' },
              { key: 'deliverable', label: 'Deliverables' },
              { key: 'acceptance', label: 'Acceptance' },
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
            <section key={group.kind} aria-label={group.meta.heading}>
              <div className="flex items-center justify-between gap-2 border-b border-rule pb-2">
                <h3 className="font-sans text-[11px] font-semibold tracking-[0.06em] text-muted uppercase">
                  {group.meta.heading}
                </h3>
                <span className="font-mono text-[11px] text-subtle tabular-nums">
                  {group.entries.filter((e) => e.done).length}/{group.entries.length}
                </span>
              </div>

              <ul className="divide-y divide-rule">
                {group.entries.map((entry) => {
                  const isEditing = editingId === entry.id;
                  const showTbc =
                    !entry.done &&
                    (entry.statusLabel === 'To be confirmed' ||
                      (group.kind === 'acceptance' && !entry.done));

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
                          <div className="flex items-center gap-2">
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
                              className="h-8 flex-1 border-b border-ink bg-transparent px-1 text-sm text-ink focus:outline-none"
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
                        ) : (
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
                            {showTbc && (
                              <span className="font-mono text-[10px] text-missing italic">
                                To be confirmed
                              </span>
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
            </section>
          ))}
        </div>
      )}

      <form
        onSubmit={handleAdd}
        className="flex flex-wrap items-center gap-3 border-t border-rule pt-4 sm:flex-nowrap"
      >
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
          className="h-9 min-w-[180px] flex-1 border-b border-rule bg-transparent px-1 text-sm text-ink placeholder:text-subtle transition-colors focus:border-ink focus:outline-none"
        />
        <button
          type="submit"
          disabled={!newText.trim()}
          className="inline-flex h-8 shrink-0 items-center gap-1 rounded-md bg-ink px-3 text-xs font-medium text-white transition-colors hover:bg-[#2E2A27] disabled:bg-ink/30"
        >
          <Plus className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Add</span>
        </button>
      </form>
    </div>
  );
}
