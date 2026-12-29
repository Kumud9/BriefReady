import React, { useMemo, useState } from 'react';
import { Eye, EyeOff } from 'lucide-react';
import { buildHighlightSegments } from '../utils/highlightEvidence.js';
import { StatusMicroIcon } from './EditorialVisuals.jsx';

const MARK_CLASS = {
  confirmed: 'evidence-mark evidence-mark-confirmed',
  unclear: 'evidence-mark evidence-mark-unclear',
};

export function ClientMessageCard({
  originalMessage,
  items,
  activeItemId,
  onSelectItem,
  onHoverItem,
}) {
  const [showAllHighlights, setShowAllHighlights] = useState(true);

  const counts = useMemo(() => {
    const summary = { confirmed: 0, unclear: 0, missing: 0 };
    for (const item of items) {
      if (summary[item.status] !== undefined) {
        summary[item.status] += 1;
      }
    }
    return summary;
  }, [items]);

  // Keep all matching quote spans mounted so CSS background-size can smoothly
  // sweep in/out like a marker pen whenever highlights are hovered or toggled.
  const segments = useMemo(
    () =>
      buildHighlightSegments(originalMessage, items, {
        activeItemId,
        showAll: true,
      }),
    [originalMessage, items, activeItemId]
  );

  const activeItem = useMemo(
    () => items.find((item) => item.id === activeItemId) || null,
    [items, activeItemId]
  );

  const activeQuotes = useMemo(() => {
    if (!activeItem) return [];
    if (Array.isArray(activeItem.evidenceQuotes) && activeItem.evidenceQuotes.length > 0) {
      return activeItem.evidenceQuotes;
    }
    return activeItem.evidence ? [activeItem.evidence] : [];
  }, [activeItem]);

  const sharedMatches = useMemo(() => {
    if (!activeItemId) return [];
    const matchingSegment = segments.find(
      (seg) =>
        seg.type === 'highlight' &&
        Array.isArray(seg.relatedItemIds) &&
        seg.relatedItemIds.includes(activeItemId) &&
        seg.relatedItemIds.length > 1
    );
    if (!matchingSegment) return [];
    return matchingSegment.relatedItemIds
      .map((id) => items.find((item) => item.id === id))
      .filter(Boolean);
  }, [segments, activeItemId, items]);

  return (
    <aside aria-labelledby="original-message-heading" className="min-w-0 space-y-5">
      <div className="flex items-center justify-between gap-3 border-b border-rule pb-3">
        <h2
          id="original-message-heading"
          className="font-sans text-xs font-semibold tracking-[0.06em] text-muted uppercase"
        >
          Original Client Message
        </h2>

        <button
          type="button"
          onClick={() => setShowAllHighlights((prev) => !prev)}
          className="inline-flex h-6 items-center gap-1.5 text-[11px] font-medium text-muted transition-colors hover:text-ink"
          title={
            showAllHighlights
              ? 'Highlight only the selected item'
              : 'Show all highlights'
          }
        >
          {showAllHighlights ? (
            <>
              <Eye className="h-3 w-3" aria-hidden="true" />
              <span>Highlights</span>
            </>
          ) : (
            <>
              <EyeOff className="h-3 w-3" aria-hidden="true" />
              <span>Muted</span>
            </>
          )}
        </button>
      </div>

      <div className="whitespace-pre-wrap break-words py-1 text-[19px] leading-[1.85] font-normal tracking-[-0.005em] text-ink sm:text-[21px]">
        {segments.map((segment) => {
          if (segment.type !== 'highlight') {
            return <React.Fragment key={segment.key}>{segment.text}</React.Fragment>;
          }

          const markClass = MARK_CLASS[segment.status] || MARK_CLASS.unclear;
          const isMuted = !showAllHighlights && !segment.isActive;
          return (
            <mark
              key={segment.key}
              role="button"
              tabIndex={0}
              data-item-id={segment.itemId}
              data-related-ids={
                Array.isArray(segment.relatedItemIds)
                  ? segment.relatedItemIds.join(',')
                  : segment.itemId
              }
              data-active={segment.isActive ? 'true' : 'false'}
              data-muted={isMuted ? 'true' : 'false'}
              onClick={() => onSelectItem(segment.itemId)}
              onMouseEnter={() => onHoverItem(segment.itemId)}
              onMouseLeave={() => onHoverItem(null)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' || event.key === ' ') {
                  event.preventDefault();
                  onSelectItem(segment.itemId);
                }
              }}
              title={`${segment.label} (${segment.status})`}
              className={`cursor-pointer text-ink ${markClass}`}
            >
              {segment.text}
            </mark>
          );
        })}
      </div>

      <div className="space-y-3 border-t border-rule pt-4">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-muted">
          <span className="inline-flex items-center gap-1.5">
            <StatusMicroIcon status="confirmed" className="h-3.5 w-3.5 text-confirmed" />
            <span className="tabular-nums">{counts.confirmed} Confirmed</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <StatusMicroIcon status="unclear" className="h-3.5 w-3.5 text-unclear" />
            <span className="tabular-nums">{counts.unclear} Unclear</span>
          </span>
          <span className="inline-flex items-center gap-1.5">
            <StatusMicroIcon status="missing" className="h-3.5 w-3.5 text-missing" />
            <span className="tabular-nums">{counts.missing} Missing</span>
          </span>
        </div>

        {activeItem && activeQuotes.length > 0 && (
          <div className="animate-fade-in space-y-1.5 border-l-2 border-ink pl-3 text-xs">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="font-medium text-ink">{activeItem.label}</span>
              <span className="text-subtle">·</span>
              <span className="capitalize text-muted">{activeItem.status}</span>
            </div>
            <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
              <span className="text-[11px] font-medium text-subtle">Original quote:</span>
              {activeQuotes.map((quote, idx) => (
                <span key={`${activeItem.id}-aq-${idx}`} className="font-mono text-[11px] text-muted">
                  “{quote}”
                </span>
              ))}
            </div>
            {sharedMatches.length > 1 && (
              <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                <span className="text-[11px] text-subtle">Also linked:</span>
                {sharedMatches
                  .filter((match) => match.id !== activeItem.id)
                  .map((match) => (
                    <button
                      key={match.id}
                      type="button"
                      onClick={() => onSelectItem(match.id)}
                      className="rounded border border-rule bg-surface px-1.5 py-0.5 text-[11px] font-medium text-ink hover:border-ink"
                    >
                      {match.label}
                    </button>
                  ))}
              </div>
            )}
          </div>
        )}
      </div>
    </aside>
  );
}
