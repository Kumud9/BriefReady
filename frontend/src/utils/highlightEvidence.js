/**
 * Verifies whether an extracted item's evidence quote exists verbatim
 * (case-insensitive) inside the original client message.
 *
 * Enforces the core trust rule: "No Evidence, No Confirmation."
 * AI suggestions without matching source evidence can never render as Confirmed.
 */
function normalizeWhitespace(value) {
  return value.replace(/\s+/g, ' ').trim().toLowerCase();
}

function getItemQuotes(item) {
  const quotes = [];
  if (typeof item?.evidence === 'string' && item.evidence.trim()) {
    quotes.push(item.evidence.trim());
  }
  if (Array.isArray(item?.evidenceQuotes)) {
    for (const q of item.evidenceQuotes) {
      if (typeof q === 'string' && q.trim() && !quotes.includes(q.trim())) {
        quotes.push(q.trim());
      }
    }
  }
  return quotes;
}

export function hasVerifiedSourceEvidence(item, originalMessage) {
  if (!originalMessage || typeof originalMessage !== 'string') return false;
  const quotes = getItemQuotes(item);
  if (quotes.length === 0) return false;
  const lowerMsg = originalMessage.toLowerCase();
  const normMsg = normalizeWhitespace(originalMessage);
  return quotes.some((quote) => {
    if (lowerMsg.includes(quote.toLowerCase())) return true;
    const normQuote = normalizeWhitespace(quote);
    return Boolean(normQuote) && normMsg.includes(normQuote);
  });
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
/**
 * Finds all non-overlapping occurrences of `quote` inside `text` without ever
 * modifying the original request text.
 * - Prefers word-boundary matches for short single-word alphanumeric quotes so
 *   short words (e.g. "app") do not accidentally highlight inside "application".
 * - Falls back to whitespace-flexible matching when a quote spans newlines/spaces.
 */
function findAllQuoteRanges(text, lowerText, quote) {
  const cleaned = quote.trim();
  if (!cleaned) return [];

  const tokens = cleaned.split(/\s+/).filter(Boolean);
  if (tokens.length === 0) return [];

  const escaped = tokens.map((tok) => tok.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  const startsWord = /^\w/.test(cleaned);
  const endsWord = /\w$/.test(cleaned);
  const isShortSingleWord = tokens.length === 1 && cleaned.length <= 4 && startsWord && endsWord;

  if (isShortSingleWord) {
    const boundaryPattern = new RegExp(`\\b${escaped[0]}\\b`, 'gi');
    const boundaryMatches = [];
    let match;
    while ((match = boundaryPattern.exec(text)) !== null) {
      boundaryMatches.push({ start: match.index, end: match.index + match[0].length });
    }
    if (boundaryMatches.length > 0) {
      return boundaryMatches;
    }
  }

  const lowerQuote = cleaned.toLowerCase();
  const directMatches = [];
  let searchFrom = 0;
  while (searchFrom < lowerText.length) {
    const idx = lowerText.indexOf(lowerQuote, searchFrom);
    if (idx === -1) break;
    directMatches.push({ start: idx, end: idx + cleaned.length });
    searchFrom = idx + cleaned.length;
  }
  if (directMatches.length > 0) {
    return directMatches;
  }

  const flexPattern = new RegExp(escaped.join('\\s+'), 'gi');
  const flexMatches = [];
  let flexMatch;
  while ((flexMatch = flexPattern.exec(text)) !== null) {
    if (flexMatch[0].length === 0) break;
    flexMatches.push({ start: flexMatch.index, end: flexMatch.index + flexMatch[0].length });
  }
  return flexMatches;
}

export function buildHighlightSegments(text, items = [], { activeItemId = null, showAll = true } = {}) {
  if (!text) return [];

  const lowerText = text.toLowerCase();
  const candidates = [];

  for (const item of items) {
    if (item.status === 'missing') continue;
    if (!showAll && activeItemId && item.id !== activeItemId) continue;
    if (!showAll && !activeItemId) continue;

    const quotes = getItemQuotes(item);
    for (const quote of quotes) {
      const ranges = findAllQuoteRanges(text, lowerText, quote);
      for (const range of ranges) {
        candidates.push({
          start: range.start,
          end: range.end,
          itemId: item.id,
          status: item.status,
          label: item.label,
          isActive: item.id === activeItemId,
        });
      }
    }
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
    const overlapping = accepted.find(
      (existing) => candidate.start < existing.end && candidate.end > existing.start
    );
    if (!overlapping) {
      accepted.push({
        ...candidate,
        relatedItemIds: [candidate.itemId],
      });
    } else if (!overlapping.relatedItemIds.includes(candidate.itemId)) {
      overlapping.relatedItemIds.push(candidate.itemId);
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
      relatedItemIds: span.relatedItemIds,
      status: span.status,
      label: span.label,
      isActive: span.isActive || (activeItemId ? span.relatedItemIds.includes(activeItemId) : false),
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
