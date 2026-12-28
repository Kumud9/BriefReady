const STATUS_LABEL = {
  confirmed: 'Confirmed',
  unclear: 'Unclear',
  missing: 'Missing',
};

const PRIORITY_RANK = {
  P1: 1,
  P2: 2,
  P3: 3,
};

export function sortQuestionsByPriority(questions = []) {
  return [...questions].sort((a, b) => {
    const rankA = PRIORITY_RANK[a.priority] ?? 99;
    const rankB = PRIORITY_RANK[b.priority] ?? 99;
    return rankA - rankB;
  });
}

export function formatBriefAsMarkdown({
  projectTitle = 'Untitled Project Brief',
  originalMessage,
  items,
  questions,
  checklist,
}) {
  const lines = [];

  lines.push(`# ${projectTitle.trim() || 'Untitled Project Brief'}`);
  lines.push('');
  lines.push('_Generated with BriefReady · No Evidence, No Confirmation._');
  lines.push('');
  lines.push('## Original Client Request');
  lines.push('');
  lines.push(`> ${originalMessage.trim().replace(/\n/g, '\n> ')}`);
  lines.push('');

  lines.push('## Structured Brief Items');
  lines.push('');
  for (const item of items) {
    const statusLabel = STATUS_LABEL[item.status] || item.status;
    const valueText =
      item.status === 'confirmed'
        ? item.value || item.evidence || 'Confirmed'
        : item.value || 'To be confirmed';
    const evidenceText = item.evidence ? `"${item.evidence}"` : 'None — To be confirmed';
    const editedTag = item.source === 'user' ? ' _(edited)_' : '';
    lines.push(`- **[${statusLabel}] ${item.category} — ${item.label}**: ${valueText}${editedTag}`);
    if (item.summary) {
      lines.push(`  - Notes: ${item.summary}`);
    }
    lines.push(`  - Evidence: \`${evidenceText}\``);
  }
  lines.push('');

  lines.push('## Prioritised Clarification Questions');
  lines.push('');
  for (const q of sortQuestionsByPriority(questions)) {
    lines.push(`- **[${q.priority}]** ${q.question}`);
    if (q.rationale) {
      lines.push(`  - _Why it matters:_ ${q.rationale}`);
    }
  }
  lines.push('');

  const deliverables = checklist.filter((c) => (c.kind || 'deliverable') === 'deliverable');
  const acceptance = checklist.filter((c) => c.kind === 'acceptance');

  lines.push('## Deliverables Checklist');
  lines.push('');
  if (deliverables.length > 0) {
    lines.push('### Deliverables');
    lines.push('');
    for (const entry of deliverables) {
      lines.push(`- [${entry.done ? 'x' : ' '}] ${entry.text}`);
    }
    lines.push('');
  }
  if (acceptance.length > 0) {
    lines.push('### Acceptance Criteria');
    lines.push('');
    for (const entry of acceptance) {
      const suffix = !entry.done && entry.statusLabel ? ` _(${entry.statusLabel})_` : '';
      lines.push(`- [${entry.done ? 'x' : ' '}] ${entry.text}${suffix}`);
    }
    lines.push('');
  }

  return lines.join('\n');
}

export function formatQuestionsAsText(questions = []) {
  return sortQuestionsByPriority(questions)
    .map((q, index) => `${index + 1}. [${q.priority}] ${q.question}`)
    .join('\n');
}

export function downloadBriefMarkdown(briefData, filename = 'briefready-summary.md') {
  const content = formatBriefAsMarkdown(briefData);
  const blob = new Blob([content], { type: 'text/markdown;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  URL.revokeObjectURL(url);
}
