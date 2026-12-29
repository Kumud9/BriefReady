import { jsPDF } from 'jspdf';
import autoTable from 'jspdf-autotable';
import { sortQuestionsByPriority } from './exportBrief.js';

const PAGE_WIDTH = 210; // A4 width in mm
const PAGE_HEIGHT = 297; // A4 height in mm
const MARGIN_LEFT = 18;
const MARGIN_RIGHT = 18;
const MARGIN_TOP = 24;
const MARGIN_BOTTOM = 20;
const CONTENT_WIDTH = PAGE_WIDTH - MARGIN_LEFT - MARGIN_RIGHT; // 174mm exact grid

const SPACING = {
  sectionGap: 7,
  subsectionGap: 3.5,
  tableGap: 5.5,
  paragraphGap: 4.5,
};

const COLORS = {
  // BriefReady warm editorial palette + muted burgundy accent
  pageCanvas: [252, 251, 248],
  paper: [247, 245, 240],
  paperSubtle: [241, 238, 231],
  tableAlt: [250, 248, 244],
  white: [255, 255, 255],
  rule: [226, 220, 209],
  ruleStrong: [204, 196, 183],

  ink: [28, 25, 23],
  muted: [87, 83, 78],
  subtle: [115, 108, 102],

  accent: [127, 29, 46], // Muted burgundy primary accent
  accentBg: [250, 242, 244],

  confirmedText: [22, 101, 52],
  confirmedBg: [238, 246, 240],
  unclearText: [146, 64, 14],
  unclearBg: [252, 245, 234],
  missingText: [159, 18, 57],
  missingBg: [251, 240, 243],
  proposedText: [82, 78, 73],
  proposedBg: [242, 239, 232],
};

const PRIORITY_STANDARD_DESC = {
  P1: 'Blocks important project decisions or development.',
  P2: 'Influences implementation, scope or delivery.',
  P3: 'Optional preferences or lower-impact details.',
};

/**
 * Normalizes Unicode text for standard WinAnsi PDF Type1 fonts while keeping
 * typographic quotes, dashes, European accents, and clean ASCII fallbacks for
 * symbols outside CP1252 (such as arrows, checkmarks, and non-Latin glyphs).
 */
export function formatPdfText(value) {
  if (value === null || value === undefined) return '';
  let text = String(value);
  text = text
    .replace(/\r\n/g, '\n')
    .replace(/\r/g, '\n')
    .replace(/[\u00A0\u2007\u202F]/g, ' ')
    .replace(/[\u200B-\u200D\uFEFF]/g, '')
    .replace(/\u2192/g, '->')
    .replace(/\u2190/g, '<-')
    .replace(/\u2713|\u2714/g, '[x]')
    .replace(/\u2717|\u2718/g, '[ ]')
    .replace(/\u2026/g, '...')
    .replace(/\u20B9/g, 'INR ');

  // Keep ASCII, CP1252/Latin-1, and WinAnsi punctuation; replace unsupported codepoints safely.
  let out = '';
  for (const ch of text) {
    const code = ch.codePointAt(0);
    if (
      code === 0x09 ||
      code === 0x0a ||
      (code >= 0x20 && code <= 0xff) ||
      code === 0x2013 ||
      code === 0x2014 ||
      code === 0x2018 ||
      code === 0x2019 ||
      code === 0x201c ||
      code === 0x201d ||
      code === 0x2022 ||
      code === 0x20ac ||
      code === 0x2122
    ) {
      out += ch;
    } else {
      const nfkd = ch.normalize('NFKD').replace(/[\u0300-\u036f]/g, '');
      if (nfkd && /^[\x20-\x7E]+$/.test(nfkd)) {
        out += nfkd;
      } else {
        out += '?';
      }
    }
  }
  return out;
}

export function buildPdfFilename(projectTitle = 'Project_Brief', date = new Date()) {
  const safeTitle = (projectTitle || 'Project_Brief')
    .trim()
    .replace(/[^a-zA-Z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .slice(0, 48) || 'Project_Brief';
  const yyyy = date.getFullYear();
  const mm = String(date.getMonth() + 1).padStart(2, '0');
  const dd = String(date.getDate()).padStart(2, '0');
  return `BriefReady_${safeTitle}_${yyyy}-${mm}-${dd}.pdf`;
}

function getBadgeColors(rawValue) {
  const val = (rawValue || '').toLowerCase();
  if (
    val.includes('confirmed') ||
    val.includes('completed') ||
    val.includes('resolved') ||
    val.includes('reviewed') ||
    val.includes('answered') ||
    val.includes('mitigated')
  ) {
    return { textColor: COLORS.confirmedText, fillColor: COLORS.confirmedBg };
  }
  if (
    val.includes('missing') ||
    val.includes('unresolved') ||
    val.startsWith('p1')
  ) {
    return { textColor: COLORS.missingText, fillColor: COLORS.missingBg };
  }
  if (
    val.includes('unclear') ||
    val.includes('follow-up') ||
    val.includes('needs clarification') ||
    val.startsWith('p2')
  ) {
    return { textColor: COLORS.unclearText, fillColor: COLORS.unclearBg };
  }
  if (
    val.includes('proposed') ||
    val.includes('pending') ||
    val.includes('unconfirmed') ||
    val.startsWith('p3')
  ) {
    return { textColor: COLORS.proposedText, fillColor: COLORS.proposedBg };
  }
  return null;
}

function computeOverallStatus({ items = [], questions = [] }) {
  const confirmed = items.filter((i) => i.status === 'confirmed').length;
  const unclear = items.filter((i) => i.status === 'unclear').length;
  const missing = items.filter((i) => i.status === 'missing').length;
  const pendingQuestions = questions.length;

  if (confirmed === 0 && (unclear > 0 || missing > 0)) {
    return 'Needs Initial Scope Clarification';
  }
  if (unclear === 0 && missing === 0 && pendingQuestions === 0) {
    return 'Confirmed & Ready for Execution';
  }
  return 'Draft in Clarification';
}

function getLineHeightMm(fontSizePt, lineHeightFactor = 1.38) {
  return fontSizePt * 0.352778 * lineHeightFactor;
}

function ensureSectionSpace(doc, cursorY, requiredHeight = 46) {
  if (cursorY + requiredHeight > PAGE_HEIGHT - MARGIN_BOTTOM) {
    doc.addPage();
    return MARGIN_TOP;
  }
  return cursorY;
}

function drawSectionHeading(doc, cursorY, title, subtitle = '', minBodyHeight = 28) {
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(8.8);
  const subtitleLines = subtitle
    ? doc.splitTextToSize(formatPdfText(subtitle), CONTENT_WIDTH)
    : [];
  const subHeight = subtitleLines.length > 0 ? subtitleLines.length * 4.1 + 3 : 1;
  const totalHeadingHeight = 9.5 + subHeight;

  let y = ensureSectionSpace(doc, cursorY, totalHeadingHeight + minBodyHeight);

  // Subtle top section gap
  doc.setFont('times', 'bold');
  doc.setFontSize(14);
  doc.setTextColor(...COLORS.ink);
  doc.text(formatPdfText(title), MARGIN_LEFT, y);
  y += 2.6;

  // Editorial muted burgundy accent rule + full-width warm rule
  doc.setDrawColor(...COLORS.accent);
  doc.setLineWidth(0.6);
  doc.line(MARGIN_LEFT, y, MARGIN_LEFT + 18, y);
  doc.setDrawColor(...COLORS.rule);
  doc.setLineWidth(0.25);
  doc.line(MARGIN_LEFT + 18, y, PAGE_WIDTH - MARGIN_RIGHT, y);
  y += 4.6;

  if (subtitleLines.length > 0) {
    doc.setFont('helvetica', 'normal');
    doc.setFontSize(8.8);
    doc.setTextColor(...COLORS.muted);
    doc.text(subtitleLines, MARGIN_LEFT, y, { lineHeightFactor: 1.32 });
    y += subtitleLines.length * getLineHeightMm(8.8, 1.32) + 2.2;
  } else {
    y += 1.5;
  }

  return y;
}

function drawSubsectionHeading(doc, cursorY, title, minFollowHeight = 24) {
  let y = ensureSectionSpace(doc, cursorY, 7 + minFollowHeight);
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(8.8);
  doc.setTextColor(...COLORS.accent);
  doc.text(formatPdfText(title.toUpperCase()), MARGIN_LEFT, y);

  doc.setDrawColor(...COLORS.rule);
  doc.setLineWidth(0.18);
  doc.line(MARGIN_LEFT, y + 1.6, PAGE_WIDTH - MARGIN_RIGHT, y + 1.6);

  return y + 5.2;
}

function drawEmptyNoticeCard(doc, cursorY, text) {
  doc.setFont('helvetica', 'italic');
  doc.setFontSize(8.8);
  const lineHeightFactor = 1.36;
  const lineHeightMm = getLineHeightMm(8.8, lineHeightFactor);
  const lines = doc.splitTextToSize(formatPdfText(text), CONTENT_WIDTH - 10);
  const boxHeight = Math.max(9.5, lines.length * lineHeightMm + 5);

  const y = ensureSectionSpace(doc, cursorY, boxHeight + 4);

  doc.setFillColor(...COLORS.paper);
  doc.setDrawColor(...COLORS.rule);
  doc.setLineWidth(0.25);
  doc.rect(MARGIN_LEFT, y, CONTENT_WIDTH, boxHeight, 'FD');

  doc.setFillColor(...COLORS.ruleStrong);
  doc.rect(MARGIN_LEFT, y, 1.1, boxHeight, 'F');

  doc.setFont('helvetica', 'italic');
  doc.setFontSize(8.8);
  doc.setTextColor(...COLORS.subtle);
  doc.text(lines, MARGIN_LEFT + 4.5, y + 5.2, { lineHeightFactor });

  return y + boxHeight + SPACING.paragraphGap;
}

function drawWrappedTextBox(doc, cursorY, rawText) {
  const safeText = formatPdfText(rawText || '').trim() || '(No original request recorded)';
  const fontSize = 9.5;
  const lineHeightFactor = 1.42;
  const lineHeightMm = getLineHeightMm(fontSize, lineHeightFactor);
  const padX = 5.5;
  const padTop = 5.5;
  const padBottom = 3.8;
  const innerWidth = CONTENT_WIDTH - padX * 2;

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(fontSize);
  const lines = doc.splitTextToSize(safeText, innerWidth);

  let y = ensureSectionSpace(doc, cursorY, 22);
  let idx = 0;

  while (idx < lines.length) {
    const availableHeight = PAGE_HEIGHT - MARGIN_BOTTOM - y - padTop - padBottom;
    const maxLinesHere = Math.max(1, Math.floor(availableHeight / lineHeightMm));
    const chunk = lines.slice(idx, idx + maxLinesHere);

    // Trim trailing empty paragraph spacer lines at page break boundaries cleanly
    let visibleCount = chunk.length;
    while (visibleCount > 1 && chunk[visibleCount - 1] === '') {
      visibleCount -= 1;
    }

    const boxHeight = (chunk.length - 1) * lineHeightMm + fontSize * 0.352778 + padTop + padBottom;

    doc.setFillColor(...COLORS.paper);
    doc.setDrawColor(...COLORS.rule);
    doc.setLineWidth(0.28);
    doc.rect(MARGIN_LEFT, y, CONTENT_WIDTH, boxHeight, 'FD');

    doc.setFillColor(...COLORS.accent);
    doc.rect(MARGIN_LEFT, y, 1.4, boxHeight, 'F');

    doc.setFont('helvetica', 'normal');
    doc.setFontSize(fontSize);
    doc.setTextColor(...COLORS.ink);
    doc.text(chunk, MARGIN_LEFT + padX, y + padTop, { lineHeightFactor });

    idx += chunk.length;
    y += boxHeight + SPACING.paragraphGap;

    if (idx < lines.length) {
      doc.addPage();
      y = MARGIN_TOP;
    }
  }

  return y;
}

function renderStyledTable(
  doc,
  cursorY,
  {
    head,
    body,
    columnStyles = {},
    statusColumns = [],
    centerColumns = [],
    allowRowSplit = false,
  }
) {
  const startY = ensureSectionSpace(doc, cursorY, 26);

  const hasDenseContent =
    allowRowSplit ||
    body.some((row) =>
      row.some((cell) => String(cell || '').length > 240)
    );

  const resolvedColumnStyles = {};
  for (const [colKey, styleObj] of Object.entries(columnStyles)) {
    const colIdx = Number(colKey);
    resolvedColumnStyles[colKey] = {
      ...styleObj,
      ...(centerColumns.includes(colIdx) ? { halign: 'center' } : {}),
    };
  }

  autoTable(doc, {
    startY,
    head: [head.map(formatPdfText)],
    body: body.map((row) => row.map(formatPdfText)),
    margin: {
      top: MARGIN_TOP,
      right: MARGIN_RIGHT,
      bottom: MARGIN_BOTTOM,
      left: MARGIN_LEFT,
    },
    tableWidth: CONTENT_WIDTH,
    showHead: 'everyPage',
    rowPageBreak: hasDenseContent ? 'auto' : 'avoid',
    theme: 'grid',
    styles: {
      font: 'helvetica',
      fontSize: 8.3,
      lineHeight: 1.38,
      cellPadding: { top: 2.7, right: 2.9, bottom: 2.7, left: 2.9 },
      textColor: COLORS.ink,
      fillColor: COLORS.white,
      lineColor: COLORS.rule,
      lineWidth: 0.22,
      overflow: 'linebreak',
      valign: 'top',
      halign: 'left',
    },
    headStyles: {
      fillColor: COLORS.paperSubtle,
      textColor: COLORS.ink,
      fontStyle: 'bold',
      fontSize: 8.1,
      lineColor: COLORS.ruleStrong,
      lineWidth: 0.25,
      valign: 'middle',
      cellPadding: { top: 3, right: 2.9, bottom: 3, left: 2.9 },
    },
    alternateRowStyles: {
      fillColor: COLORS.tableAlt,
    },
    columnStyles: resolvedColumnStyles,
    didParseCell: (data) => {
      if (data.section === 'head' && centerColumns.includes(data.column.index)) {
        data.cell.styles.halign = 'center';
      }
      if (data.section === 'body' && statusColumns.includes(data.column.index)) {
        const badge = getBadgeColors(data.cell.raw);
        if (badge) {
          data.cell.styles.textColor = badge.textColor;
          data.cell.styles.fillColor = badge.fillColor;
          data.cell.styles.fontStyle = 'bold';
        }
      }
    },
  });

  return (doc.lastAutoTable?.finalY ?? startY) + SPACING.tableGap;
}

/**
 * Generates a structured multi-page A4 jsPDF document from the latest frontend brief state.
 */
export function buildBriefPdfDocument(briefData) {
  const {
    projectTitle = 'Untitled Project Brief',
    projectSummary = '',
    briefVersion = '1.0',
    sessionId = null,
    originalMessage = '',
    items = [],
    questions = [],
    checklist = [],
    clarificationHistory = [],
    resolvedClarifications = [],
    explicitExclusions = [],
    assumptionsAndRisks = [],
    projectTimeline = null,
    confirmedTechnologies = [],
    generatedAt = new Date(),
  } = briefData || {};

  const doc = new jsPDF({
    orientation: 'portrait',
    unit: 'mm',
    format: 'a4',
    compress: true,
  });

  // Paint warm off-white editorial surface on Page 1 and every subsequently added page
  const paintPageBackground = () => {
    doc.setFillColor(...COLORS.pageCanvas);
    doc.rect(0, 0, PAGE_WIDTH, PAGE_HEIGHT, 'F');
  };
  paintPageBackground();
  doc.internal.events.subscribe('addPage', paintPageBackground);

  const safeTitle = formatPdfText(projectTitle.trim() || 'Untitled Project Brief');
  const safeSummary = formatPdfText(projectSummary.trim());
  const dateLabel = formatPdfText(
    generatedAt.toLocaleString(undefined, {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    })
  );

  const confirmedItems = items.filter((i) => i.status === 'confirmed');
  const unclearItems = items.filter((i) => i.status === 'unclear');
  const missingItems = items.filter((i) => i.status === 'missing');
  const verifiedExclusions = explicitExclusions.filter(
    (ex) => Array.isArray(ex.evidenceQuotes) && ex.evidenceQuotes.length > 0
  );
  const overallStatus = computeOverallStatus({ items, questions });

  const deliverableChecklist = checklist.filter(
    (c) =>
      c.checklistSection !== 'acceptance_criteria' &&
      c.kind !== 'acceptance'
  );
  const acceptanceItems = checklist.filter(
    (c) =>
      c.checklistSection === 'acceptance_criteria' || c.kind === 'acceptance'
  );
  const historyEntries =
    clarificationHistory.length > 0 ? clarificationHistory : resolvedClarifications;

  // =========================================================================
  // PAGE 1 — Cover & Project Overview
  // =========================================================================
  let y = 20;

  // Editorial warm paper masthead banner
  const bannerHeight = 16;
  doc.setFillColor(...COLORS.paper);
  doc.setDrawColor(...COLORS.rule);
  doc.setLineWidth(0.25);
  doc.rect(MARGIN_LEFT, y, CONTENT_WIDTH, bannerHeight, 'FD');

  // Muted burgundy top rule on masthead
  doc.setFillColor(...COLORS.accent);
  doc.rect(MARGIN_LEFT, y, CONTENT_WIDTH, 1.3, 'F');

  doc.setFont('times', 'bold');
  doc.setFontSize(13.5);
  doc.setTextColor(...COLORS.ink);
  doc.text('BriefReady', MARGIN_LEFT + 5, y + 8.8);

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(8.5);
  doc.setTextColor(...COLORS.muted);
  doc.text('No Evidence, No Confirmation.', MARGIN_LEFT + 31, y + 8.6);

  doc.setFont('helvetica', 'bold');
  doc.setFontSize(7.5);
  doc.setTextColor(...COLORS.accent);
  doc.text('PROJECT REQUIREMENTS BRIEF', PAGE_WIDTH - MARGIN_RIGHT - 5, y + 8.6, {
    align: 'right',
  });

  y += bannerHeight + 12;

  // Cover Document Kicker
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(8);
  doc.setTextColor(...COLORS.accent);
  doc.text('EXECUTIVE BRIEF OVERVIEW', MARGIN_LEFT, y);
  y += 7;

  // Project Title (editorial serif hierarchy)
  doc.setFont('times', 'bold');
  doc.setFontSize(23);
  doc.setTextColor(...COLORS.ink);
  const titleLines = doc.splitTextToSize(safeTitle, CONTENT_WIDTH);
  doc.text(titleLines, MARGIN_LEFT, y, { lineHeightFactor: 1.18 });
  y += titleLines.length * getLineHeightMm(23, 1.18) + 3.5;

  // Project Summary
  if (safeSummary) {
    doc.setFont('helvetica', 'normal');
    doc.setFontSize(10.5);
    doc.setTextColor(...COLORS.muted);
    const summaryLines = doc.splitTextToSize(safeSummary, CONTENT_WIDTH);
    doc.text(summaryLines, MARGIN_LEFT, y, { lineHeightFactor: 1.42 });
    y += summaryLines.length * getLineHeightMm(10.5, 1.42) + 7;
  } else {
    y += 3;
  }

  // Subtle divider before metadata
  doc.setDrawColor(...COLORS.rule);
  doc.setLineWidth(0.25);
  doc.line(MARGIN_LEFT, y, PAGE_WIDTH - MARGIN_RIGHT, y);
  y += 6;

  // Metadata table (exact 174mm width: 46 + 128)
  const metaRows = [
    ['Generated Date', dateLabel],
    ['Brief Version', `v${formatPdfText(briefVersion || '1.0')}`],
    ['Overall Status', formatPdfText(overallStatus)],
  ];
  if (sessionId) {
    metaRows.push(['Session ID', formatPdfText(sessionId)]);
  }
  if (projectTimeline?.delivery_timeframe) {
    metaRows.push(['Confirmed Timeline', formatPdfText(projectTimeline.delivery_timeframe)]);
  }
  if (Array.isArray(confirmedTechnologies) && confirmedTechnologies.length > 0) {
    metaRows.push([
      'Confirmed Stack',
      formatPdfText(confirmedTechnologies.map((t) => t.name).join(', ')),
    ]);
  }

  y = renderStyledTable(doc, y, {
    head: ['Document Metadata', 'Details'],
    body: metaRows,
    columnStyles: {
      0: { cellWidth: 46, fontStyle: 'bold', textColor: COLORS.muted },
      1: { cellWidth: CONTENT_WIDTH - 46 },
    },
    statusColumns: [1],
  });

  // Requirement & Planning KPI Grid (2 rows x 3 cards = 174mm exact)
  y += 2;
  doc.setFont('helvetica', 'bold');
  doc.setFontSize(8.8);
  doc.setTextColor(...COLORS.accent);
  doc.text('REQUIREMENT & PLANNING OVERVIEW', MARGIN_LEFT, y);
  y += 5;

  const cardGap = 4.5;
  const cardWidth = (CONTENT_WIDTH - cardGap * 2) / 3; // 55mm exact
  const primaryHeight = 22;
  const primaryCards = [
    {
      label: 'Confirmed Requirements',
      count: String(confirmedItems.length),
      text: COLORS.confirmedText,
      bg: COLORS.confirmedBg,
    },
    {
      label: 'Unclear Requirements',
      count: String(unclearItems.length),
      text: COLORS.unclearText,
      bg: COLORS.unclearBg,
    },
    {
      label: 'Missing Decisions',
      count: String(missingItems.length),
      text: COLORS.missingText,
      bg: COLORS.missingBg,
    },
  ];

  primaryCards.forEach((card, idx) => {
    const x = MARGIN_LEFT + idx * (cardWidth + cardGap);
    doc.setFillColor(...card.bg);
    doc.setDrawColor(...COLORS.rule);
    doc.setLineWidth(0.25);
    doc.rect(x, y, cardWidth, primaryHeight, 'FD');

    doc.setFillColor(...card.text);
    doc.rect(x, y, 1.3, primaryHeight, 'F');

    doc.setFont('helvetica', 'bold');
    doc.setFontSize(16);
    doc.setTextColor(...card.text);
    doc.text(card.count, x + 5, y + 10);

    doc.setFont('helvetica', 'normal');
    doc.setFontSize(8.2);
    doc.setTextColor(...card.text);
    doc.text(card.label, x + 5, y + 17);
  });
  y += primaryHeight + 4.5;

  const secondaryHeight = 18.5;
  const secondaryCards = [
    { label: 'Deliverables & Items', count: String(deliverableChecklist.length) },
    { label: 'Acceptance Criteria', count: String(acceptanceItems.length) },
    { label: 'Pending Questions', count: String(questions.length) },
  ];

  secondaryCards.forEach((card, idx) => {
    const x = MARGIN_LEFT + idx * (cardWidth + cardGap);
    doc.setFillColor(...COLORS.paper);
    doc.setDrawColor(...COLORS.rule);
    doc.setLineWidth(0.25);
    doc.rect(x, y, cardWidth, secondaryHeight, 'FD');

    doc.setFillColor(...COLORS.ruleStrong);
    doc.rect(x, y, 1.3, secondaryHeight, 'F');

    doc.setFont('helvetica', 'bold');
    doc.setFontSize(13.5);
    doc.setTextColor(...COLORS.ink);
    doc.text(card.count, x + 5, y + 8.5);

    doc.setFont('helvetica', 'normal');
    doc.setFontSize(8);
    doc.setTextColor(...COLORS.muted);
    doc.text(card.label, x + 5, y + 14.5);
  });
  y += secondaryHeight + 7;

  // Scope Readiness Notice Card on Cover Page
  const readinessMessage =
    questions.length === 0 && unclearItems.length === 0 && missingItems.length === 0
      ? 'All extracted scope requirements are backed by direct request or client clarification evidence. Review deliverables and acceptance criteria before kickoff.'
      : `${questions.length} pending clarification question${questions.length === 1 ? '' : 's'}, ${unclearItems.length} unclear item${unclearItems.length === 1 ? '' : 's'}, and ${missingItems.length} missing decision${missingItems.length === 1 ? '' : 's'} remain open for client sign-off.`;
  doc.setFont('helvetica', 'normal');
  doc.setFontSize(8.6);
  const readinessLines = doc.splitTextToSize(
    formatPdfText(readinessMessage),
    CONTENT_WIDTH - 11
  );
  const readinessHeight = Math.max(15, readinessLines.length * getLineHeightMm(8.6, 1.38) + 10);
  if (y + readinessHeight <= PAGE_HEIGHT - MARGIN_BOTTOM) {
    const badge = getBadgeColors(overallStatus);
    const barColor = badge?.textColor || COLORS.accent;
    doc.setFillColor(...COLORS.paper);
    doc.setDrawColor(...COLORS.rule);
    doc.setLineWidth(0.25);
    doc.rect(MARGIN_LEFT, y, CONTENT_WIDTH, readinessHeight, 'FD');

    doc.setFillColor(...barColor);
    doc.rect(MARGIN_LEFT, y, 1.4, readinessHeight, 'F');

    doc.setFont('helvetica', 'bold');
    doc.setFontSize(8);
    doc.setTextColor(...barColor);
    doc.text('SCOPE READINESS NOTE', MARGIN_LEFT + 5.5, y + 5.2);

    doc.setFont('helvetica', 'normal');
    doc.setFontSize(8.6);
    doc.setTextColor(...COLORS.muted);
    doc.text(readinessLines, MARGIN_LEFT + 5.5, y + 10.2, { lineHeightFactor: 1.38 });
  }

  // Start Section 2 cleanly on Page 2
  doc.addPage();
  y = MARGIN_TOP;

  // =========================================================================
  // SECTION 2 — Original Client Request
  // =========================================================================
  let sectionNo = 2;
  y = drawSectionHeading(
    doc,
    y,
    `${sectionNo}. Original Client Request`,
    'Verbatim client request preserved as submitted without modification.',
    22
  );
  sectionNo += 1;
  y = drawWrappedTextBox(doc, y, originalMessage);
  y += SPACING.sectionGap - 4;

  // =========================================================================
  // SECTION 3 — Project Scope
  // =========================================================================
  y = drawSectionHeading(
    doc,
    y,
    `${sectionNo}. Project Scope`,
    'Confirmed scope, unclear items, missing decisions, and verified explicit exclusions.',
    34
  );
  sectionNo += 1;

  const formatEvidenceColumn = (item) => {
    const quotes =
      Array.isArray(item.evidenceQuotes) && item.evidenceQuotes.length > 0
        ? item.evidenceQuotes
        : item.evidence
          ? [item.evidence]
          : [];
    const parts = [];
    if (quotes.length > 0) {
      parts.push(`Original: ${quotes.map((q) => `"${q}"`).join('; ')}`);
    } else {
      parts.push('Original: None in request');
    }
    if (Array.isArray(item.clarificationEvidence) && item.clarificationEvidence.length > 0) {
      parts.push(
        `Clarification: ${item.clarificationEvidence
          .map((ce) => `"${ce.answer}"`)
          .join('; ')}`
      );
    }
    return parts.join('\n');
  };

  const formatDescriptionColumn = (item) => {
    const parts = [];
    if (item.summary) parts.push(item.summary);
    if (item.ambiguityFlag && item.status === 'unclear') {
      parts.push(`Unclear aspect: ${item.ambiguityFlag}`);
    }
    if (item.notes) parts.push(`Reviewer note: ${item.notes}`);
    return parts.join('\n') || '-';
  };

  // 3.1 Confirmed Requirements (sum: 33 + 23 + 23 + 48 + 47 = 174mm)
  y = drawSubsectionHeading(
    doc,
    y,
    `Confirmed Requirements (${confirmedItems.length})`,
    confirmedItems.length > 0 ? 24 : 12
  );
  if (confirmedItems.length === 0) {
    y = drawEmptyNoticeCard(doc, y, 'No confirmed requirements have been locked yet.');
  } else {
    y = renderStyledTable(doc, y, {
      head: ['Requirement', 'Category', 'Status', 'Description & Notes', 'Source Evidence'],
      body: confirmedItems.map((item) => [
        `${item.label}${item.manuallyEdited ? ' [Edited]' : item.manuallyAdded ? ' [Added]' : ''}`,
        item.category || 'Requirement',
        'Confirmed',
        formatDescriptionColumn(item),
        formatEvidenceColumn(item),
      ]),
      columnStyles: {
        0: { cellWidth: 33, fontStyle: 'bold' },
        1: { cellWidth: 23 },
        2: { cellWidth: 23 },
        3: { cellWidth: 48 },
        4: { cellWidth: 47 },
      },
      statusColumns: [2],
      centerColumns: [2],
    });
  }

  // 3.2 Unclear Requirements (sum: 36 + 23 + 62 + 53 = 174mm)
  y = drawSubsectionHeading(
    doc,
    y,
    `Unclear Requirements (${unclearItems.length})`,
    unclearItems.length > 0 ? 24 : 12
  );
  if (unclearItems.length === 0) {
    y = drawEmptyNoticeCard(doc, y, 'No unclear requirements remaining.');
  } else {
    y = renderStyledTable(doc, y, {
      head: ['Requirement', 'Status', 'What Remains Unclear & Notes', 'Original Quote'],
      body: unclearItems.map((item) => [
        `${item.label}${item.manuallyEdited ? ' [Edited]' : ''}`,
        'Unclear',
        formatDescriptionColumn(item),
        formatEvidenceColumn(item),
      ]),
      columnStyles: {
        0: { cellWidth: 36, fontStyle: 'bold' },
        1: { cellWidth: 23 },
        2: { cellWidth: 62 },
        3: { cellWidth: 53 },
      },
      statusColumns: [1],
      centerColumns: [1],
    });
  }

  // 3.3 Missing Decisions (sum: 33 + 24 + 23 + 52 + 42 = 174mm)
  y = drawSubsectionHeading(
    doc,
    y,
    `Missing Decisions (${missingItems.length})`,
    missingItems.length > 0 ? 24 : 12
  );
  if (missingItems.length === 0) {
    y = drawEmptyNoticeCard(doc, y, 'No missing scope decisions detected.');
  } else {
    y = renderStyledTable(doc, y, {
      head: ['Missing Field', 'Category', 'Status', 'Description & Notes', 'Source Evidence'],
      body: missingItems.map((item) => [
        item.label,
        item.category || 'Missing',
        'Missing',
        formatDescriptionColumn(item),
        formatEvidenceColumn(item),
      ]),
      columnStyles: {
        0: { cellWidth: 33, fontStyle: 'bold' },
        1: { cellWidth: 24 },
        2: { cellWidth: 23 },
        3: { cellWidth: 52 },
        4: { cellWidth: 42 },
      },
      statusColumns: [2],
      centerColumns: [2],
    });
  }

  // 3.4 Explicit Exclusions (sum: 34 + 31 + 61 + 48 = 174mm)
  y = drawSubsectionHeading(
    doc,
    y,
    `Explicit Exclusions (${verifiedExclusions.length})`,
    verifiedExclusions.length > 0 ? 24 : 12
  );
  if (verifiedExclusions.length === 0) {
    y = drawEmptyNoticeCard(
      doc,
      y,
      'No explicit exclusions were stated in the original client request or clarifications.'
    );
  } else {
    y = renderStyledTable(doc, y, {
      head: ['Excluded Item', 'Status', 'Description', 'Supporting Evidence'],
      body: verifiedExclusions.map((ex) => [
        ex.item,
        'Confirmed Exclusion',
        ex.description || '-',
        ex.evidenceQuotes.map((q) => `"${q}"`).join('; '),
      ]),
      columnStyles: {
        0: { cellWidth: 34, fontStyle: 'bold' },
        1: { cellWidth: 31 },
        2: { cellWidth: 61 },
        3: { cellWidth: 48 },
      },
      statusColumns: [1],
      centerColumns: [1],
    });
  }

  y += SPACING.sectionGap - 4;

  // =========================================================================
  // SECTION 4 — Clarification History (sum: 15 + 49 + 47 + 33 + 30 = 174mm)
  // =========================================================================
  y = drawSectionHeading(
    doc,
    y,
    `${sectionNo}. Clarification History`,
    'Client answers recorded during clarification. Stored separately from original request quotations.',
    historyEntries.length > 0 ? 28 : 14
  );
  sectionNo += 1;

  if (historyEntries.length === 0) {
    y = drawEmptyNoticeCard(doc, y, 'No client clarification answers have been recorded yet.');
  } else {
    y = renderStyledTable(doc, y, {
      head: ['ID', 'Clarification Question', 'Client Answer', 'Linked Requirement', 'Status'],
      body: historyEntries.map((entry, idx) => {
        const qId = entry.questionId || entry.question_id || `Q-${idx + 1}`;
        const qText = entry.questionText || entry.original_question || '';
        const linked =
          entry.linkedRequirementName ||
          entry.sourceRequirement ||
          entry.linkedItemName ||
          entry.linkedRequirementId ||
          '-';
        const statusLabel = entry.resolved
          ? 'Resolved'
          : entry.status === 'needs_follow_up'
            ? 'Needs follow-up'
            : 'Unresolved';
        return [qId, qText, `"${entry.answer || ''}"`, linked, statusLabel];
      }),
      columnStyles: {
        0: { cellWidth: 15, fontStyle: 'bold' },
        1: { cellWidth: 49 },
        2: { cellWidth: 47 },
        3: { cellWidth: 33 },
        4: { cellWidth: 30 },
      },
      statusColumns: [4],
      centerColumns: [0, 4],
    });
  }

  y += SPACING.sectionGap - 4;

  // =========================================================================
  // SECTION 5 — Deliverables Checklist (sum: 54 + 34 + 61 + 25 = 174mm)
  // =========================================================================
  y = drawSectionHeading(
    doc,
    y,
    `${sectionNo}. Deliverables Checklist`,
    'Confirmed deliverables, functional items, and technical constraints reflecting latest edits.',
    deliverableChecklist.length > 0 ? 28 : 14
  );
  sectionNo += 1;

  if (deliverableChecklist.length === 0) {
    y = drawEmptyNoticeCard(
      doc,
      y,
      'No confirmed deliverables yet. Resolve pending scope questions to populate deliverables.'
    );
  } else {
    const sectionLabels = {
      deliverables: 'Deliverable',
      functional_requirements: 'Functional Requirement',
      technical_constraints: 'Technical Constraint',
    };
    y = renderStyledTable(doc, y, {
      head: ['Deliverable / Item', 'Category', 'Description & Notes', 'Status'],
      body: deliverableChecklist.map((entry) => {
        const secLabel =
          entry.category ||
          sectionLabels[entry.checklistSection] ||
          'Deliverable';
        const descParts = [];
        if (entry.requirementName && entry.requirementName !== entry.text) {
          descParts.push(`Requirement: ${entry.requirementName}`);
        }
        if (entry.notes) {
          descParts.push(`Note: ${entry.notes}`);
        }
        const descText = descParts.length > 0 ? descParts.join('\n') : entry.text;
        return [
          `${entry.text}${entry.manuallyEdited ? ' [Edited]' : entry.manuallyAdded ? ' [Added]' : ''}`,
          secLabel,
          descText,
          entry.done ? 'Completed' : 'Pending',
        ];
      }),
      columnStyles: {
        0: { cellWidth: 54, fontStyle: 'bold' },
        1: { cellWidth: 34 },
        2: { cellWidth: 61 },
        3: { cellWidth: 25 },
      },
      statusColumns: [3],
      centerColumns: [3],
    });
  }

  y += SPACING.sectionGap - 4;

  // =========================================================================
  // SECTION 6 — Acceptance Criteria (sum: 42 + 107 + 25 = 174mm)
  // =========================================================================
  y = drawSectionHeading(
    doc,
    y,
    `${sectionNo}. Acceptance Criteria`,
    'Testable criteria grouped by requirement. Proposed criteria remain unconfirmed until reviewed.',
    acceptanceItems.length > 0 ? 28 : 14
  );
  sectionNo += 1;

  if (acceptanceItems.length === 0) {
    y = drawEmptyNoticeCard(doc, y, 'No acceptance criteria have been defined yet.');
  } else {
    const sortedAcceptance = [...acceptanceItems].sort((a, b) =>
      (a.requirementName || 'General').localeCompare(b.requirementName || 'General')
    );
    y = renderStyledTable(doc, y, {
      head: ['Requirement', 'Testable Acceptance Criterion', 'Status'],
      body: sortedAcceptance.map((entry) => {
        const isReviewed = entry.done || entry.confirmationStatus === 'reviewed';
        const criterionText = entry.notes
          ? `${entry.text}\nNote: ${entry.notes}`
          : entry.text;
        return [
          entry.requirementName || 'General Acceptance Criteria',
          criterionText,
          isReviewed ? 'Reviewed' : 'Proposed',
        ];
      }),
      columnStyles: {
        0: { cellWidth: 42, fontStyle: 'bold' },
        1: { cellWidth: 107 },
        2: { cellWidth: 25 },
      },
      statusColumns: [2],
      centerColumns: [2],
    });
  }

  y += SPACING.sectionGap - 4;

  // =========================================================================
  // SECTION 7 — Assumptions & Risks (sum: 21 + 35 + 30 + 30 + 31 + 27 = 174mm)
  // =========================================================================
  if (assumptionsAndRisks.length > 0) {
    y = drawSectionHeading(
      doc,
      y,
      `${sectionNo}. Assumptions and Risks`,
      'Identified planning risks and unconfirmed assumptions requiring client confirmation.',
      28
    );
    sectionNo += 1;

    y = renderStyledTable(doc, y, {
      head: ['Type', 'Description', 'Reason / Source', 'Potential Impact', 'Recommended Action', 'Status'],
      body: assumptionsAndRisks.map((ar) => {
        const statusLabel =
          ar.confirmationStatus === 'mitigated'
            ? 'Mitigated'
            : ar.confirmationStatus === 'unconfirmed'
              ? 'Unconfirmed'
              : 'Needs clarification';
        return [
          ar.kind === 'assumption' ? 'Assumption' : 'Risk',
          ar.description || '-',
          ar.supportingSourceOrReason || '-',
          ar.potentialImpact || '-',
          ar.recommendedAction || '-',
          statusLabel,
        ];
      }),
      columnStyles: {
        0: { cellWidth: 21, fontStyle: 'bold' },
        1: { cellWidth: 35 },
        2: { cellWidth: 30 },
        3: { cellWidth: 30 },
        4: { cellWidth: 31 },
        5: { cellWidth: 27 },
      },
      statusColumns: [5],
      centerColumns: [5],
    });

    y += SPACING.sectionGap - 4;
  }

  // =========================================================================
  // SECTION 8 — Pending Decisions (sum: 17 + 35 + 62 + 60 = 174mm)
  // =========================================================================
  y = drawSectionHeading(
    doc,
    y,
    `${sectionNo}. Pending Decisions`,
    'Unresolved clarification questions prioritized by project impact.',
    questions.length > 0 ? 28 : 14
  );

  const sortedPending = sortQuestionsByPriority(questions);
  if (sortedPending.length === 0) {
    y = drawEmptyNoticeCard(doc, y, 'All client clarification decisions have been resolved.');
  } else {
    y = renderStyledTable(doc, y, {
      head: ['Priority', 'Topic / Linked Item', 'Unresolved Question', 'Priority Rationale'],
      body: sortedPending.map((q) => {
        const standard = PRIORITY_STANDARD_DESC[q.priority] || '';
        const rationaleParts = [];
        if (standard) rationaleParts.push(standard);
        if (q.priorityReason) rationaleParts.push(q.priorityReason);
        else if (q.rationale) rationaleParts.push(q.rationale);
        return [
          q.priority || 'P2',
          [q.topic, q.linkedItemName].filter(Boolean).join(' · ') || 'General',
          q.question,
          rationaleParts.join('\n') || '-',
        ];
      }),
      columnStyles: {
        0: { cellWidth: 17 },
        1: { cellWidth: 35 },
        2: { cellWidth: 62 },
        3: { cellWidth: 60 },
      },
      statusColumns: [0],
      centerColumns: [0],
    });
  }

  // =========================================================================
  // Post-render Running Headers & Footers with Accurate Page Numbers
  // =========================================================================
  const totalPages = doc.getNumberOfPages();
  const headerTitle =
    safeTitle.length > 62 ? `${safeTitle.slice(0, 59)}...` : safeTitle;

  for (let page = 1; page <= totalPages; page += 1) {
    doc.setPage(page);

    if (page > 1) {
      // Muted burgundy header marker
      doc.setFillColor(...COLORS.accent);
      doc.rect(MARGIN_LEFT, 10.6, 2.2, 2.2, 'F');

      doc.setFont('times', 'bold');
      doc.setFontSize(9.5);
      doc.setTextColor(...COLORS.ink);
      doc.text('BriefReady', MARGIN_LEFT + 4.2, 12.6);

      doc.setFont('helvetica', 'normal');
      doc.setFontSize(8.2);
      doc.setTextColor(...COLORS.subtle);
      doc.text('·  Project Requirements Brief', MARGIN_LEFT + 22, 12.5);

      doc.setFont('helvetica', 'normal');
      doc.setFontSize(8.3);
      doc.setTextColor(...COLORS.muted);
      doc.text(headerTitle, PAGE_WIDTH - MARGIN_RIGHT, 12.5, { align: 'right' });

      doc.setDrawColor(...COLORS.rule);
      doc.setLineWidth(0.25);
      doc.line(MARGIN_LEFT, 16, PAGE_WIDTH - MARGIN_RIGHT, 16);
    }

    doc.setDrawColor(...COLORS.rule);
    doc.setLineWidth(0.25);
    doc.line(MARGIN_LEFT, PAGE_HEIGHT - 14.5, PAGE_WIDTH - MARGIN_RIGHT, PAGE_HEIGHT - 14.5);

    doc.setFont('helvetica', 'normal');
    doc.setFontSize(7.8);
    doc.setTextColor(...COLORS.subtle);
    doc.text(
      'BriefReady · No Evidence, No Confirmation.',
      MARGIN_LEFT,
      PAGE_HEIGHT - 9.2
    );

    doc.setFont('helvetica', 'normal');
    doc.setFontSize(7.8);
    doc.setTextColor(...COLORS.subtle);
    doc.text(dateLabel, PAGE_WIDTH / 2, PAGE_HEIGHT - 9.2, { align: 'center' });

    doc.setFont('helvetica', 'bold');
    doc.setFontSize(8);
    doc.setTextColor(...COLORS.muted);
    doc.text(
      `Page ${page} of ${totalPages}`,
      PAGE_WIDTH - MARGIN_RIGHT,
      PAGE_HEIGHT - 9.2,
      { align: 'right' }
    );
  }

  return doc;
}

/**
 * Generates and downloads the formatted BriefReady PDF using a Blob Object URL,
 * revoking the temporary URL safely after triggering the download.
 */
export async function downloadBriefPdf(briefData) {
  const doc = buildBriefPdfDocument(briefData);
  const filename = buildPdfFilename(briefData?.projectTitle);
  const pdfBlob = doc.output('blob');
  const url = URL.createObjectURL(pdfBlob);

  try {
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
  } finally {
    window.setTimeout(() => {
      URL.revokeObjectURL(url);
    }, 1000);
  }

  return {
    filename,
    pageCount: doc.getNumberOfPages(),
  };
}
