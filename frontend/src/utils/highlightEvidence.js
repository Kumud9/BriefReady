/**
 * Verifies whether an extracted item's evidence quote exists verbatim
 * (case-insensitive) inside the original client message.
 *
 * Enforces the core trust rule: "No Evidence, No Confirmation."
 * AI suggestions without matching source evidence can never render as Confirmed.
 */
export function hasVerifiedSourceEvidence(item, originalMessage) {
  if (!item?.evidence || typeof item.evidence !== 'string') return false;
  if (!originalMessage || typeof originalMessage !== 'string') return false;
  const quote = item.evidence.trim();
  if (!quote) return false;
  return originalMessage.toLowerCase().includes(quote.toLowerCase());
}

export function normalizeBriefItems(items = [], originalMessage = '') {
  return items.map((item) => {
    const rawStatus =
      item.status === 'confirmed' || item.status === 'unclear' || item.status === 'missing'
        ? item.status
        : 'unclear';
    const verified = hasVerifiedSourceEvidence(item, originalMessage);
    const isUserConfirmed = Boolean(item.userConfirmed);

    // Trust rule enforcement: downgrade unverified AI "confirmed" items.
    const downgradedFromConfirmed =
      rawStatus === 'confirmed' && !verified && !isUserConfirmed;
    const status = downgradedFromConfirmed ? 'unclear' : rawStatus;

    const value =
      status === 'confirmed'
        ? (item.value && item.value.trim()) || item.evidence || 'Confirmed'
        : item.value && item.value.trim() && item.source === 'user'
          ? item.value.trim()
          : 'To be confirmed';

    return {
      ...item,
      status,
      value,
      evidenceVerified: verified,
      downgradedFromConfirmed,
      source: item.source || 'ai',
    };
  });
}

/**
 * Builds non-overlapping text segments for inline evidence highlighting
 * inside the sticky original client message card.
 *
 * Handles duplicate quotes, case differences, and overlapping spans cleanly.
 * When `activeItemId` is supplied, its evidence takes precedence over overlaps.
 */
export function buildHighlightSegments(text, items = [], { activeItemId = null, showAll = true } = {}) {
  if (!text) return [];

  const lowerText = text.toLowerCase();
  const candidates = [];

  for (const item of items) {
    if (!item?.evidence || typeof item.evidence !== 'string') continue;
    if (item.status === 'missing') continue;
    if (!showAll && activeItemId && item.id !== activeItemId) continue;
    if (!showAll && !activeItemId) continue;

    const quote = item.evidence.trim();
    if (!quote) continue;

    const start = lowerText.indexOf(quote.toLowerCase());
    if (start === -1) continue;

    candidates.push({
      start,
      end: start + quote.length,
      itemId: item.id,
      status: item.status,
      label: item.label,
      isActive: item.id === activeItemId,
    });
  }

  if (candidates.length === 0) {
    return [{ type: 'text', text, key: 'plain-0' }];
  }

  // Prioritize active item first, then earlier position, then longer span.
  const prioritized = [...candidates].sort((a, b) => {
    if (a.isActive !== b.isActive) return a.isActive ? -1 : 1;
    if (a.start !== b.start) return a.start - b.start;
    return (b.end - b.start) - (a.end - a.start);
  });

  const accepted = [];
  for (const candidate of prioritized) {
    const overlaps = accepted.some(
      (existing) => candidate.start < existing.end && candidate.end > existing.start
    );
    if (!overlaps) {
      accepted.push(candidate);
    }
  }

  accepted.sort((a, b) => a.start - b.start);

  const segments = [];
  let cursor = 0;

  accepted.forEach((span, index) => {
    if (span.start > cursor) {
      segments.push({
        type: 'text',
        text: text.slice(cursor, span.start),
        key: `text-${cursor}-${span.start}`,
      });
    }

    segments.push({
      type: 'highlight',
      text: text.slice(span.start, span.end),
      itemId: span.itemId,
      status: span.status,
      label: span.label,
      isActive: span.isActive,
      key: `mark-${span.itemId}-${index}`,
    });

    cursor = span.end;
  });

  if (cursor < text.length) {
    segments.push({
      type: 'text',
      text: text.slice(cursor),
      key: `text-${cursor}-${text.length}`,
    });
  }

  return segments;
}
