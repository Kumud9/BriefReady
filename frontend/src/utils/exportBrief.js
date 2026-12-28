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
  projectSummary = '',
  originalMessage,
  items,
  questions,
  checklist,
  clarificationHistory = [],
  resolvedClarifications = [],
  explicitExclusions = [],
  assumptionsAndRisks = [],
}) {
  const lines = [];

  lines.push(`# ${projectTitle.trim() || 'Untitled Project Brief'}`);
  lines.push('');
  lines.push('_Generated with BriefReady · No Evidence, No Confirmation._');
  if (projectSummary && projectSummary.trim()) {
    lines.push('');
    lines.push(projectSummary.trim());
  }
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
    const quotes =
      Array.isArray(item.evidenceQuotes) && item.evidenceQuotes.length > 0
        ? item.evidenceQuotes.map((q) => `"${q}"`).join(', ')
        : item.evidence
          ? `"${item.evidence}"`
          : 'None — To be confirmed';
    const evidenceText = quotes;
    const editedTag = item.source === 'user' ? ' _(edited)_' : '';
    lines.push(`- **[${statusLabel}] ${item.category} — ${item.label}**: ${valueText}${editedTag}`);
    if (item.summary) {
      lines.push(`  - Description: ${item.summary}`);
    }
    if (item.notes) {
      lines.push(`  - Reviewer Notes: ${item.notes}`);
    }
    lines.push(`  - Original Request Evidence: \`${evidenceText}\``);
    if (Array.isArray(item.clarificationEvidence) && item.clarificationEvidence.length > 0) {
      for (const ce of item.clarificationEvidence) {
        lines.push(`  - Client Clarification Answer (${ce.questionId || 'clarification'}): "${ce.answer}"`);
      }
    }
  }
  lines.push('');

  const historyEntries =
    clarificationHistory.length > 0 ? clarificationHistory : resolvedClarifications;
  if (historyEntries.length > 0) {
    lines.push('## Client Decisions & Clarification History');
    lines.push('');
    for (const entry of historyEntries) {
      const qId = entry.questionId || entry.question_id || 'Q';
      const qText = entry.questionText || entry.original_question || '';
      const statusLabel = entry.resolved ? 'Resolved' : entry.status || 'Unresolved';
      lines.push(`- **[${qId} · ${statusLabel}]** ${qText}`);
      lines.push(`  - Client Answer: "${entry.answer}"`);
      if (entry.linkedRequirementId || entry.linkedRequirementName) {
        lines.push(
          `  - Linked Requirement: ${[entry.linkedRequirementId, entry.linkedRequirementName]
            .filter(Boolean)
            .join(' — ')}`
        );
      }
      if (entry.answeredAt) {
        lines.push(`  - Answered At: ${entry.answeredAt}`);
      }
    }
    lines.push('');
  }

  lines.push('## Prioritised Clarification Questions');
  lines.push('');
  for (const q of sortQuestionsByPriority(questions)) {
    lines.push(`- **[${q.priority}]** ${q.question}`);
    if (q.rationale) {
      lines.push(`  - _Why it matters:_ ${q.rationale}`);
    }
  }
  lines.push('');

  if (explicitExclusions.length > 0) {
    lines.push('## Explicit Exclusions');
    lines.push('');
    for (const ex of explicitExclusions) {
      const quotes = (ex.evidenceQuotes || []).map((q) => `"${q}"`).join(', ');
      lines.push(`- **${ex.item}**: ${ex.description} _(Evidence: ${quotes})_`);
    }
    lines.push('');
  }

  const deliverables = checklist.filter(
    (c) =>
      (c.checklistSection || (c.kind === 'acceptance' ? 'acceptance_criteria' : 'deliverables')) ===
      'deliverables'
  );
  const functionalReqs = checklist.filter(
    (c) => c.checklistSection === 'functional_requirements'
  );
  const techConstraints = checklist.filter(
    (c) => c.checklistSection === 'technical_constraints'
  );
  const acceptance = checklist.filter(
    (c) =>
      c.checklistSection === 'acceptance_criteria' || c.kind === 'acceptance'
  );

  lines.push('## Deliverables & Scope Checklist');
  lines.push('');
  if (deliverables.length > 0) {
    lines.push('### Deliverables');
    lines.push('');
    for (const entry of deliverables) {
      lines.push(`- [${entry.done ? 'x' : ' '}] **[${entry.category || 'Deliverable'}]** ${entry.text}`);
      if (entry.notes) {
        lines.push(`  - Notes: ${entry.notes}`);
      }
    }
    lines.push('');
  }
  if (functionalReqs.length > 0) {
    lines.push('### Functional Requirements');
    lines.push('');
    for (const entry of functionalReqs) {
      lines.push(`- [${entry.done ? 'x' : ' '}] **[${entry.category || 'Feature'}]** ${entry.text}`);
      if (entry.notes) {
        lines.push(`  - Notes: ${entry.notes}`);
      }
    }
    lines.push('');
  }
  if (techConstraints.length > 0) {
    lines.push('### Technical Constraints');
    lines.push('');
    for (const entry of techConstraints) {
      lines.push(`- [${entry.done ? 'x' : ' '}] **[${entry.category || 'Constraint'}]** ${entry.text}`);
      if (entry.notes) {
        lines.push(`  - Notes: ${entry.notes}`);
      }
    }
    lines.push('');
  }
  if (acceptance.length > 0) {
    lines.push('### Proposed Acceptance Criteria');
    lines.push('');
    for (const entry of acceptance) {
      const suffix = entry.statusLabel ? ` _(${entry.statusLabel})_` : '';
      lines.push(`- [${entry.done ? 'x' : ' '}] ${entry.text}${suffix}`);
      if (entry.notes) {
        lines.push(`  - Notes: ${entry.notes}`);
      }
    }
    lines.push('');
  }

  if (assumptionsAndRisks.length > 0) {
    lines.push('## Assumptions & Risks');
    lines.push('');
    for (const ar of assumptionsAndRisks) {
      lines.push(`- **[${ar.kind.toUpperCase()} · ${ar.confirmationStatus}]** ${ar.description}`);
      lines.push(`  - Reason / Source: ${ar.supportingSourceOrReason}`);
      lines.push(`  - Potential Impact: ${ar.potentialImpact}`);
      lines.push(`  - Recommended Action: ${ar.recommendedAction}`);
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
