import { normalizeBriefItems } from './highlightEvidence.js';

export const EMPTY_USER_EDITS = {
  projectTitle: null,
  projectSummary: null,
  itemsById: {},
  addedItems: [],
  deletedItemIds: [],
  checklistById: {},
  addedChecklist: [],
  deletedChecklistIds: [],
};

export function createEmptyBriefSnapshot() {
  return {
    briefVersion: '1.0',
    projectTitle: 'Untitled Project Brief',
    projectSummary: '',
    items: [],
    questions: [],
    checklist: [],
    resolvedClarifications: [],
    clarificationHistory: [],
    projectTimeline: null,
    confirmedTechnologies: [],
    explicitExclusions: [],
    pendingConfirmation: [],
    assumptionsAndRisks: [],
  };
}

function normalizeNameKey(text) {
  return (text || '').trim().toLowerCase().replace(/\s+/g, ' ');
}

export function briefSnapshotFromApiResult(result, originalMessage = '', fallbackTitle = 'Untitled Project Brief') {
  const verifiedItems = normalizeBriefItems(result?.items || [], originalMessage);
  const inferredType = verifiedItems.find(
    (item) => item.status === 'confirmed' && item.value && item.value !== 'To be confirmed'
  );

  return {
    briefVersion: result?.briefVersion || '1.0',
    projectTitle:
      result?.projectTitle ||
      (inferredType ? `${inferredType.value} Project Brief` : fallbackTitle),
    projectSummary: result?.projectSummary || '',
    items: verifiedItems,
    questions: Array.isArray(result?.questions) ? result.questions : [],
    checklist: Array.isArray(result?.checklist) ? result.checklist : [],
    resolvedClarifications: Array.isArray(result?.resolvedClarifications)
      ? result.resolvedClarifications
      : [],
    clarificationHistory: Array.isArray(result?.clarificationHistory)
      ? result.clarificationHistory
      : [],
    projectTimeline: result?.projectTimeline || null,
    confirmedTechnologies: Array.isArray(result?.confirmedTechnologies)
      ? result.confirmedTechnologies
      : [],
    explicitExclusions: Array.isArray(result?.explicitExclusions)
      ? result.explicitExclusions
      : [],
    pendingConfirmation: Array.isArray(result?.pendingConfirmation)
      ? result.pendingConfirmation
      : [],
    assumptionsAndRisks: Array.isArray(result?.assumptionsAndRisks)
      ? result.assumptionsAndRisks
      : [],
  };
}

function hasFieldConflict(editedFields, field, baseSnapshot, backendVal, userVal) {
  if (!editedFields.includes(field)) return false;
  if (!baseSnapshot || baseSnapshot[field] === undefined) return false;
  const baseVal = baseSnapshot[field];
  return backendVal !== baseVal && backendVal !== userVal;
}

/**
 * Merges the latest backend-generated brief with separate userEdits without
 * silently overwriting manual edits, duplicating requirements, or fabricating
 * original evidence quotations.
 */
export function deriveMergedBrief({
  backendBrief,
  userEdits = EMPTY_USER_EDITS,
  originalMessage = '',
}) {
  const base = backendBrief || createEmptyBriefSnapshot();
  const edits = userEdits || EMPTY_USER_EDITS;
  const deletedItems = new Set(edits.deletedItemIds || []);
  const deletedChecklist = new Set(edits.deletedChecklistIds || []);

  const mergedBackendItems = [];
  const seenIds = new Set();
  const seenLabels = new Set();

  for (const backendItem of base.items || []) {
    if (deletedItems.has(backendItem.id)) {
      continue;
    }

    seenIds.add(backendItem.id);
    if (backendItem.label) {
      seenLabels.add(normalizeNameKey(backendItem.label));
    }

    const edit = edits.itemsById?.[backendItem.id];
    if (!edit) {
      mergedBackendItems.push(backendItem);
      continue;
    }

    const editedFields = Array.isArray(edit.editedFields) ? edit.editedFields : [];
    const conflictingFields = [];

    if (
      hasFieldConflict(
        editedFields,
        'label',
        edit.baseSnapshot,
        backendItem.label,
        edit.label
      )
    ) {
      conflictingFields.push('label');
    }
    if (
      hasFieldConflict(
        editedFields,
        'summary',
        edit.baseSnapshot,
        backendItem.summary,
        edit.summary
      )
    ) {
      conflictingFields.push('summary');
    }
    if (
      hasFieldConflict(
        editedFields,
        'status',
        edit.baseSnapshot,
        backendItem.status,
        edit.status
      )
    ) {
      conflictingFields.push('status');
    }

    // Keep original evidence quotations strictly from backendItem — editing
    // descriptions or titles never rewrites or fabricates source quotations.
    const mergedItem = {
      ...backendItem,
      ...(editedFields.includes('category') ? { category: edit.category } : {}),
      ...(editedFields.includes('label') ? { label: edit.label } : {}),
      ...(editedFields.includes('value') ? { value: edit.value } : {}),
      ...(editedFields.includes('summary') ? { summary: edit.summary } : {}),
      ...(editedFields.includes('status') ? { status: edit.status } : {}),
      ...(editedFields.includes('userConfirmed')
        ? { userConfirmed: Boolean(edit.userConfirmed) }
        : {}),
      ...(edit.notes !== undefined ? { notes: edit.notes } : {}),
      manuallyEdited: editedFields.length > 0 || Boolean(edit.notes),
      editedFields,
      hasConflict: conflictingFields.length > 0,
      conflictInfo:
        conflictingFields.length > 0
          ? {
              conflictingFields,
              backendLabel: backendItem.label,
              backendSummary: backendItem.summary,
              backendStatus: backendItem.status,
            }
          : null,
    };

    mergedBackendItems.push(mergedItem);
  }

  // Append user-added requirements while avoiding duplicates by ID or exact title.
  const customItems = [];
  for (const added of edits.addedItems || []) {
    if (deletedItems.has(added.id)) continue;
    if (seenIds.has(added.id)) continue;
    const labelKey = normalizeNameKey(added.label);
    if (labelKey && seenLabels.has(labelKey)) continue;
    seenIds.add(added.id);
    if (labelKey) seenLabels.add(labelKey);
    customItems.push({
      ...added,
      source: 'user',
      manuallyAdded: true,
    });
  }

  const normalizedItems = normalizeBriefItems(
    [...mergedBackendItems, ...customItems],
    originalMessage
  );

  // Merge checklist entries while preserving user edits, completion state, and added items.
  const mergedChecklist = [];
  const seenChecklistIds = new Set();
  const seenChecklistText = new Set();

  for (const entry of base.checklist || []) {
    if (deletedChecklist.has(entry.id)) continue;
    seenChecklistIds.add(entry.id);
    seenChecklistText.add(normalizeNameKey(entry.text));

    const chkEdit = edits.checklistById?.[entry.id];
    if (!chkEdit) {
      mergedChecklist.push(entry);
      continue;
    }

    const editedFields = Array.isArray(chkEdit.editedFields) ? chkEdit.editedFields : [];
    const nextKind = editedFields.includes('kind') ? chkEdit.kind : entry.kind;
    const nextDone = chkEdit.done !== undefined ? Boolean(chkEdit.done) : entry.done;
    const nextSection =
      nextKind === 'acceptance'
        ? 'acceptance_criteria'
        : entry.checklistSection || 'deliverables';
    const isProposed =
      nextKind === 'acceptance' &&
      entry.confirmationStatus !== 'reviewed' &&
      !nextDone &&
      !editedFields.includes('text');

    mergedChecklist.push({
      ...entry,
      ...(editedFields.includes('text') ? { text: chkEdit.text } : {}),
      kind: nextKind,
      checklistSection: nextSection,
      ...(editedFields.includes('statusLabel')
        ? { statusLabel: chkEdit.statusLabel }
        : nextKind === 'acceptance'
          ? {
              statusLabel: isProposed
                ? 'Proposed — review required'
                : 'Reviewed',
              confirmationStatus: isProposed ? 'proposed' : 'reviewed',
            }
          : {}),
      done: nextDone,
      ...(chkEdit.notes !== undefined ? { notes: chkEdit.notes } : {}),
      manuallyEdited:
        editedFields.some((f) => f !== 'done') || Boolean(chkEdit.notes),
    });
  }

  for (const addedEntry of edits.addedChecklist || []) {
    if (deletedChecklist.has(addedEntry.id)) continue;
    if (seenChecklistIds.has(addedEntry.id)) continue;
    const textKey = normalizeNameKey(addedEntry.text);
    if (textKey && seenChecklistText.has(textKey)) continue;
    seenChecklistIds.add(addedEntry.id);
    if (textKey) seenChecklistText.add(textKey);
    mergedChecklist.push({
      ...addedEntry,
      checklistSection:
        addedEntry.kind === 'acceptance' ? 'acceptance_criteria' : 'deliverables',
      manuallyAdded: true,
    });
  }

  return {
    briefVersion: base.briefVersion || '1.0',
    projectTitle:
      edits.projectTitle !== null && edits.projectTitle !== undefined
        ? edits.projectTitle
        : base.projectTitle,
    projectSummary:
      edits.projectSummary !== null && edits.projectSummary !== undefined
        ? edits.projectSummary
        : base.projectSummary,
    items: normalizedItems,
    questions: base.questions || [],
    checklist: mergedChecklist,
    resolvedClarifications: base.resolvedClarifications || [],
    clarificationHistory: base.clarificationHistory || [],
    projectTimeline: base.projectTimeline || null,
    confirmedTechnologies: base.confirmedTechnologies || [],
    explicitExclusions: (base.explicitExclusions || []).filter(
      (ex) => Array.isArray(ex.evidenceQuotes) && ex.evidenceQuotes.length > 0
    ),
    pendingConfirmation: base.pendingConfirmation || [],
    assumptionsAndRisks: base.assumptionsAndRisks || [],
  };
}

export function dismissItemConflict(userEdits, itemId, backendItem) {
  const existing = userEdits?.itemsById?.[itemId];
  if (!existing || !backendItem) return userEdits;
  return {
    ...userEdits,
    itemsById: {
      ...userEdits.itemsById,
      [itemId]: {
        ...existing,
        baseSnapshot: {
          label: backendItem.label,
          summary: backendItem.summary,
          status: backendItem.status,
        },
      },
    },
  };
}

export function acceptBackendItemUpdate(userEdits, itemId) {
  const existing = userEdits?.itemsById?.[itemId];
  if (!existing) return userEdits;
  const nextItemsById = { ...userEdits.itemsById };
  if (existing.notes) {
    // Keep user's notes while accepting backend's updated title/description/status.
    nextItemsById[itemId] = {
      notes: existing.notes,
      editedFields: ['notes'],
      editedAt: existing.editedAt,
    };
  } else {
    delete nextItemsById[itemId];
  }
  return {
    ...userEdits,
    itemsById: nextItemsById,
  };
}
