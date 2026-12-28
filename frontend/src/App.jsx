import React, { useEffect, useMemo, useRef, useState } from 'react';
import { ArrowUpRight, Check, CheckSquare, FileText, HelpCircle } from 'lucide-react';
import { EXAMPLE_REQUEST, REQUEST_TIMEOUT_MS } from './data/mockBrief.js';
import {
  generateFinalBrief,
  mapClarificationRecord,
  regenerateUpdatedBrief,
  submitClarificationAnswer,
  USE_MOCK_DATA,
} from './services/briefApi.js';
import {
  acceptBackendItemUpdate,
  briefSnapshotFromApiResult,
  createEmptyBriefSnapshot,
  deriveMergedBrief,
  dismissItemConflict,
  EMPTY_USER_EDITS,
} from './utils/briefState.js';
import {
  clearPersistedSession,
  isSessionExpired,
  loadPersistedSession,
  savePersistedSession,
} from './utils/sessionPersistence.js';
import { formatBriefAsMarkdown } from './utils/exportBrief.js';
import { Header } from './components/Header.jsx';
import { InlineErrorBanner } from './components/InlineErrorBanner.jsx';
import { RequestComposer } from './components/RequestComposer.jsx';
import { BriefWorkspace } from './components/BriefWorkspace.jsx';
import { PaperGrainOverlay } from './components/EditorialVisuals.jsx';

const DEFAULT_PROJECT_TITLE = 'Untitled Project Brief';

export default function App() {
  const [initialRestored] = useState(() => loadPersistedSession());

  const [requestText, setRequestText] = useState(
    () => initialRestored?.requestText || initialRestored?.originalMessage || ''
  );
  const [originalMessage, setOriginalMessage] = useState(
    () => initialRestored?.originalMessage || ''
  );
  const [initialBrief, setInitialBrief] = useState(
    () => initialRestored?.initialBrief || createEmptyBriefSnapshot()
  );
  const [backendBrief, setBackendBrief] = useState(
    () =>
      initialRestored?.backendBrief ||
      initialRestored?.initialBrief ||
      createEmptyBriefSnapshot()
  );
  const [userEdits, setUserEdits] = useState(
    () => initialRestored?.userEdits || EMPTY_USER_EDITS
  );
  const [pendingAnswers, setPendingAnswers] = useState(
    () => initialRestored?.pendingAnswers || {}
  );
  const [hasBrief, setHasBrief] = useState(() =>
    Boolean(initialRestored?.originalMessage || initialRestored?.backendBrief)
  );

  const [activeTab, setActiveTab] = useState(
    () => initialRestored?.uiState?.activeTab || 'items'
  );
  const [itemsFilter, setItemsFilter] = useState(
    () => initialRestored?.uiState?.itemsFilter || 'all'
  );
  const [focusedQuestionId, setFocusedQuestionId] = useState(null);
  const [activeItemId, setActiveItemId] = useState(null);
  const [hoveredItemId, setHoveredItemId] = useState(null);

  const [isLoading, setIsLoading] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [error, setError] = useState(null);
  const [sessionId, setSessionId] = useState(
    () => initialRestored?.sessionId || null
  );
  const [sessionType, setSessionType] = useState(
    () => initialRestored?.sessionType || 'guest'
  );
  const [guestToken, setGuestToken] = useState(
    () => initialRestored?.guestToken || null
  );
  const [sessionExpiresAt, setSessionExpiresAt] = useState(
    () => initialRestored?.expiresAt || null
  );
  const [clarificationResults, setClarificationResults] = useState(
    () => initialRestored?.clarificationResults || {}
  );
  const [isSessionLoading, setIsSessionLoading] = useState(false);
  const [sessionError, setSessionError] = useState(() =>
    initialRestored?.expired
      ? {
          status: 410,
          code: 'SESSION_EXPIRED',
          message:
            'Your guest clarification session has expired. Your original request and local edits were restored—start a new brief session to continue.',
        }
      : null
  );
  const [isCopied, setIsCopied] = useState(false);
  const [toastMessage, setToastMessage] = useState('');
  const [isExportingPdf, setIsExportingPdf] = useState(false);
  const [exportError, setExportError] = useState(null);

  const brief = useMemo(
    () =>
      deriveMergedBrief({
        backendBrief,
        userEdits,
        originalMessage,
      }),
    [backendBrief, userEdits, originalMessage]
  );

  const projectTitle = brief.projectTitle || DEFAULT_PROJECT_TITLE;
  const projectSummary = brief.projectSummary || '';
  const sessionExpired =
    isSessionExpired(sessionExpiresAt) ||
    sessionError?.status === 410 ||
    sessionError?.code === 'SESSION_EXPIRED';

  const abortControllerRef = useRef(null);
  const textareaRef = useRef(null);
  const timerRef = useRef(null);
  const toastTimerRef = useRef(null);

  useEffect(() => {
    if (!hasBrief) {
      return;
    }
    savePersistedSession({
      sessionId,
      sessionType,
      guestToken,
      expiresAt: sessionExpiresAt,
      originalMessage,
      requestText,
      initialBrief,
      backendBrief,
      userEdits,
      pendingAnswers,
      clarificationResults,
      activeTab,
      itemsFilter,
    });
  }, [
    hasBrief,
    sessionId,
    sessionType,
    guestToken,
    sessionExpiresAt,
    originalMessage,
    requestText,
    initialBrief,
    backendBrief,
    userEdits,
    pendingAnswers,
    clarificationResults,
    activeTab,
    itemsFilter,
  ]);

  useEffect(() => {
    return () => {
      if (abortControllerRef.current) {
        abortControllerRef.current.abort();
      }
      if (timerRef.current) {
        window.clearInterval(timerRef.current);
      }
      if (toastTimerRef.current) {
        window.clearTimeout(toastTimerRef.current);
      }
    };
  }, []);

  const showToast = (message) => {
    setToastMessage(message);
    if (toastTimerRef.current) {
      window.clearTimeout(toastTimerRef.current);
    }
    toastTimerRef.current = window.setTimeout(() => {
      setToastMessage('');
    }, 2800);
  };

  const stopElapsedTimer = () => {
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  };

  const runAnalysis = async (textToAnalyze = requestText) => {
    const trimmed = textToAnalyze.trim();
    if (!trimmed) return;

    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }

    const controller = new AbortController();
    abortControllerRef.current = controller;

    setError(null);
    setIsLoading(true);
    setElapsedSeconds(0);
    stopElapsedTimer();

    const maxSeconds = Math.round(REQUEST_TIMEOUT_MS / 1000);
    const startedAt = Date.now();
    timerRef.current = window.setInterval(() => {
      setElapsedSeconds(Math.min(maxSeconds, Math.floor((Date.now() - startedAt) / 1000)));
    }, 250);

    try {
      const result = await generateFinalBrief(trimmed, {
        signal: controller.signal,
      });

      const snapshot = briefSnapshotFromApiResult(
        result,
        trimmed,
        DEFAULT_PROJECT_TITLE
      );

      setOriginalMessage(trimmed);
      setInitialBrief(snapshot);
      setBackendBrief(snapshot);
      setUserEdits(EMPTY_USER_EDITS);
      setPendingAnswers({});
      setSessionId(result.sessionId || null);
      setSessionType(result.sessionType || 'guest');
      setGuestToken(result.guestToken || null);
      setSessionExpiresAt(result.expiresAt || null);
      setClarificationResults({});
      setSessionError(null);
      setHasBrief(true);
      setActiveTab('items');
      setItemsFilter('all');
      setFocusedQuestionId(null);
      setActiveItemId(null);
      setHoveredItemId(null);
      showToast('Project brief generated and session saved.');
    } catch (err) {
      if (err?.name === 'AbortError') {
        return;
      }
      setError({
        status: err?.status || null,
        code: err?.code || null,
        message:
          err?.message ||
          'Something went wrong while analyzing this request. Please try again.',
      });
    } finally {
      if (abortControllerRef.current === controller) {
        abortControllerRef.current = null;
        stopElapsedTimer();
        setIsLoading(false);
      }
    }
  };

  const handleCancel = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    stopElapsedTimer();
    setIsLoading(false);
    setElapsedSeconds(0);
  };

  const handleTryExample = () => {
    setRequestText(EXAMPLE_REQUEST);
    setError(null);
    window.setTimeout(() => {
      textareaRef.current?.focus();
    }, 0);
  };

  const handleTryAndAnalyze = () => {
    setRequestText(EXAMPLE_REQUEST);
    setError(null);
    runAnalysis(EXAMPLE_REQUEST);
  };

  const handleNewBrief = () => {
    handleCancel();
    clearPersistedSession();
    const emptySnapshot = createEmptyBriefSnapshot();
    setRequestText('');
    setOriginalMessage('');
    setInitialBrief(emptySnapshot);
    setBackendBrief(emptySnapshot);
    setUserEdits(EMPTY_USER_EDITS);
    setPendingAnswers({});
    setHasBrief(false);
    setSessionId(null);
    setSessionType('guest');
    setGuestToken(null);
    setSessionExpiresAt(null);
    setClarificationResults({});
    setSessionError(null);
    setActiveTab('items');
    setItemsFilter('all');
    setFocusedQuestionId(null);
    setActiveItemId(null);
    setHoveredItemId(null);
    setError(null);
    setExportError(null);
    setIsCopied(false);
    window.scrollTo({ top: 0, behavior: 'smooth' });
    window.setTimeout(() => {
      textareaRef.current?.focus();
    }, 80);
  };

  const handleCopyBrief = async () => {
    if (!hasBrief) return;
    const markdown = formatBriefAsMarkdown({
      projectTitle,
      projectSummary,
      originalMessage,
      items: brief.items,
      questions: brief.questions,
      checklist: brief.checklist,
      clarificationHistory: brief.clarificationHistory || [],
      resolvedClarifications: brief.resolvedClarifications || [],
      explicitExclusions: brief.explicitExclusions || [],
      assumptionsAndRisks: brief.assumptionsAndRisks || [],
    });

    try {
      await navigator.clipboard.writeText(markdown);
    } catch {
      const helper = document.createElement('textarea');
      helper.value = markdown;
      helper.style.position = 'fixed';
      helper.style.opacity = '0';
      document.body.appendChild(helper);
      helper.select();
      document.execCommand('copy');
      document.body.removeChild(helper);
    }

    setIsCopied(true);
    showToast('Brief copied to clipboard.');
    window.setTimeout(() => setIsCopied(false), 1800);
  };

  const handleExportBrief = async () => {
    if (!hasBrief || isExportingPdf) return;
    setExportError(null);
    setIsExportingPdf(true);
    try {
      const { downloadBriefPdf } = await import('./utils/exportPdf.js');
      const result = await downloadBriefPdf({
        projectTitle,
        projectSummary,
        briefVersion: brief.briefVersion || '1.0',
        sessionId,
        originalMessage,
        items: brief.items,
        questions: brief.questions,
        checklist: brief.checklist,
        clarificationHistory: brief.clarificationHistory || [],
        resolvedClarifications: brief.resolvedClarifications || [],
        explicitExclusions: brief.explicitExclusions || [],
        assumptionsAndRisks: brief.assumptionsAndRisks || [],
        projectTimeline: brief.projectTimeline || null,
        confirmedTechnologies: brief.confirmedTechnologies || [],
      });
      if (result?.filename) {
        showToast(`Downloaded ${result.filename}`);
      }
    } catch (err) {
      setExportError({
        status: null,
        code: 'PDF_EXPORT_ERROR',
        message:
          err?.message ||
          'Failed to generate PDF document. Please try downloading again.',
      });
    } finally {
      setIsExportingPdf(false);
    }
  };

  const handleChangeProjectTitle = (nextTitle) => {
    setUserEdits((prev) => ({
      ...prev,
      projectTitle: nextTitle,
    }));
  };

  const handleChangeProjectSummary = (nextSummary) => {
    setUserEdits((prev) => ({
      ...prev,
      projectSummary: nextSummary,
    }));
  };

  const handleUpdateBriefItem = (itemId, updatedItem) => {
    setUserEdits((prev) => {
      const isAdded = (prev.addedItems || []).some((entry) => entry.id === itemId);
      if (isAdded) {
        return {
          ...prev,
          addedItems: prev.addedItems.map((entry) =>
            entry.id === itemId ? { ...entry, ...updatedItem, source: 'user' } : entry
          ),
        };
      }

      const backendItem = (backendBrief.items || []).find((entry) => entry.id === itemId);
      const existingEdit = prev.itemsById?.[itemId];
      const baseSnapshot =
        existingEdit?.baseSnapshot ||
        (backendItem
          ? {
              label: backendItem.label,
              summary: backendItem.summary,
              status: backendItem.status,
            }
          : {});

      const trackedFields = ['category', 'label', 'value', 'summary', 'status', 'userConfirmed'];
      const editedFields = new Set(existingEdit?.editedFields || []);
      for (const field of trackedFields) {
        if (updatedItem[field] !== undefined) {
          if (!backendItem || updatedItem[field] !== backendItem[field]) {
            editedFields.add(field);
          }
        }
      }
      if (updatedItem.notes && updatedItem.notes.trim()) {
        editedFields.add('notes');
      }

      return {
        ...prev,
        itemsById: {
          ...prev.itemsById,
          [itemId]: {
            category: updatedItem.category,
            label: updatedItem.label,
            value: updatedItem.value,
            summary: updatedItem.summary,
            notes: updatedItem.notes || '',
            status: updatedItem.status,
            userConfirmed: Boolean(updatedItem.userConfirmed),
            editedFields: Array.from(editedFields),
            editedAt: new Date().toISOString(),
            baseSnapshot,
          },
        },
      };
    });
  };

  const handleAddBriefItem = (draft) => {
    const newItem = {
      ...draft,
      id: `user-item-${Date.now()}`,
      source: 'user',
      manuallyAdded: true,
    };
    setUserEdits((prev) => ({
      ...prev,
      addedItems: [...(prev.addedItems || []), newItem],
    }));
  };

  const handleDeleteBriefItem = (itemId) => {
    setUserEdits((prev) => {
      const isAdded = (prev.addedItems || []).some((entry) => entry.id === itemId);
      if (isAdded) {
        return {
          ...prev,
          addedItems: prev.addedItems.filter((entry) => entry.id !== itemId),
        };
      }
      const nextItemsById = { ...prev.itemsById };
      delete nextItemsById[itemId];
      const nextDeleted = new Set(prev.deletedItemIds || []);
      nextDeleted.add(itemId);
      return {
        ...prev,
        itemsById: nextItemsById,
        deletedItemIds: Array.from(nextDeleted),
      };
    });
    if (activeItemId === itemId) setActiveItemId(null);
    if (hoveredItemId === itemId) setHoveredItemId(null);
  };

  const handleAcceptBackendItemUpdate = (itemId) => {
    setUserEdits((prev) => acceptBackendItemUpdate(prev, itemId));
  };

  const handleDismissItemConflict = (itemId) => {
    const backendItem = (backendBrief.items || []).find((entry) => entry.id === itemId);
    if (!backendItem) return;
    setUserEdits((prev) => dismissItemConflict(prev, itemId, backendItem));
  };

  const handleToggleChecklistItem = (itemId) => {
    setUserEdits((prev) => {
      const isAdded = (prev.addedChecklist || []).some((entry) => entry.id === itemId);
      if (isAdded) {
        return {
          ...prev,
          addedChecklist: prev.addedChecklist.map((entry) =>
            entry.id === itemId ? { ...entry, done: !entry.done } : entry
          ),
        };
      }

      const backendEntry = (backendBrief.checklist || []).find((entry) => entry.id === itemId);
      const existingEdit = prev.checklistById?.[itemId];
      const currentDone =
        existingEdit?.done !== undefined
          ? existingEdit.done
          : Boolean(backendEntry?.done);
      const editedFields = new Set(existingEdit?.editedFields || []);
      editedFields.add('done');

      return {
        ...prev,
        checklistById: {
          ...prev.checklistById,
          [itemId]: {
            ...existingEdit,
            done: !currentDone,
            editedFields: Array.from(editedFields),
            editedAt: new Date().toISOString(),
          },
        },
      };
    });
  };

  const handleUpdateChecklistItem = (itemId, update) => {
    const nextPatch =
      typeof update === 'string' ? { text: update } : update || {};

    setUserEdits((prev) => {
      const isAdded = (prev.addedChecklist || []).some((entry) => entry.id === itemId);
      if (isAdded) {
        return {
          ...prev,
          addedChecklist: prev.addedChecklist.map((entry) =>
            entry.id === itemId ? { ...entry, ...nextPatch } : entry
          ),
        };
      }

      const existingEdit = prev.checklistById?.[itemId];
      const editedFields = new Set(existingEdit?.editedFields || []);
      if (nextPatch.text !== undefined) editedFields.add('text');
      if (nextPatch.kind !== undefined) editedFields.add('kind');
      if (nextPatch.notes !== undefined && nextPatch.notes.trim()) {
        editedFields.add('notes');
      }

      return {
        ...prev,
        checklistById: {
          ...prev.checklistById,
          [itemId]: {
            ...existingEdit,
            ...nextPatch,
            editedFields: Array.from(editedFields),
            editedAt: new Date().toISOString(),
          },
        },
      };
    });
  };

  const handleAddChecklistItem = (text, kind = 'deliverable', notes = '') => {
    const newEntry = {
      id: `user-chk-${Date.now()}`,
      kind,
      text,
      notes: notes || '',
      category: 'Custom',
      statusLabel: kind === 'acceptance' ? 'To be confirmed' : undefined,
      done: false,
      manuallyAdded: true,
    };
    setUserEdits((prev) => ({
      ...prev,
      addedChecklist: [...(prev.addedChecklist || []), newEntry],
    }));
  };

  const handleDeleteChecklistItem = (itemId) => {
    setUserEdits((prev) => {
      const isAdded = (prev.addedChecklist || []).some((entry) => entry.id === itemId);
      if (isAdded) {
        return {
          ...prev,
          addedChecklist: prev.addedChecklist.filter((entry) => entry.id !== itemId),
        };
      }
      const nextChecklistById = { ...prev.checklistById };
      delete nextChecklistById[itemId];
      const nextDeleted = new Set(prev.deletedChecklistIds || []);
      nextDeleted.add(itemId);
      return {
        ...prev,
        checklistById: nextChecklistById,
        deletedChecklistIds: Array.from(nextDeleted),
      };
    });
  };

  const handleChangePendingAnswer = (questionId, nextValue) => {
    setPendingAnswers((prev) => {
      if (!nextValue) {
        const next = { ...prev };
        delete next[questionId];
        return next;
      }
      return { ...prev, [questionId]: nextValue };
    });
  };

  const handleGenerateSession = async () => {
    if (!originalMessage.trim() || isSessionLoading) return;
    setSessionError(null);
    setIsSessionLoading(true);
    try {
      const generated = await generateFinalBrief(originalMessage);
      const snapshot = briefSnapshotFromApiResult(
        generated,
        originalMessage,
        DEFAULT_PROJECT_TITLE
      );
      setSessionId(generated.sessionId);
      setSessionType(generated.sessionType || 'guest');
      setGuestToken(generated.guestToken);
      setSessionExpiresAt(generated.expiresAt || null);
      setClarificationResults({});
      setPendingAnswers({});
      setInitialBrief(snapshot);
      setBackendBrief(snapshot);
    } catch (err) {
      setSessionError({
        status: err?.status || null,
        code: err?.code || null,
        message: err?.message || 'Could not generate brief session.',
      });
    } finally {
      setIsSessionLoading(false);
    }
  };

  const applyRegeneratedBrief = (updated) => {
    if (updated.expiresAt) {
      setSessionExpiresAt(updated.expiresAt);
    }

    const remainingQuestionIds = new Set(
      (updated.questions || []).map((question) => question.id)
    );
    setClarificationResults((prev) => {
      const next = {};
      for (const [qId, record] of Object.entries(prev)) {
        if (remainingQuestionIds.has(qId) && !record?.resolved) {
          next[qId] = record;
        }
      }
      return next;
    });

    setBackendBrief((prev) => {
      const snapshot = briefSnapshotFromApiResult(
        updated,
        originalMessage,
        prev.projectTitle || DEFAULT_PROJECT_TITLE
      );
      return {
        ...snapshot,
        clarificationHistory:
          snapshot.clarificationHistory?.length > 0
            ? snapshot.clarificationHistory
            : prev.clarificationHistory || [],
      };
    });
  };

  const handleSubmitClarificationAnswer = async (questionId, answer) => {
    if (!sessionId) return null;
    if (isSessionExpired(sessionExpiresAt)) {
      setSessionError({
        status: 410,
        code: 'SESSION_EXPIRED',
        message:
          'Your guest clarification session has expired. Start a new brief session to submit clarification answers.',
      });
      return null;
    }

    setSessionError(null);
    try {
      const response = await submitClarificationAnswer({
        sessionId,
        questionId,
        answer,
        guestToken,
      });
      const mapped = mapClarificationRecord(response);

      setClarificationResults((prev) => ({
        ...prev,
        [questionId]: response,
      }));
      handleChangePendingAnswer(questionId, '');

      setBackendBrief((prev) => {
        const nextHistory =
          mapped && !mapped.duplicateSubmission
            ? [...(prev.clarificationHistory || []), mapped]
            : prev.clarificationHistory || [];

        const nextResolved = mapped?.resolved
          ? [
              ...(prev.resolvedClarifications || []).filter(
                (r) => r.questionId !== questionId
              ),
              mapped,
            ]
          : prev.resolvedClarifications || [];

        let nextQuestions = prev.questions || [];
        if (mapped?.resolved) {
          nextQuestions = nextQuestions.filter((q) => q.id !== questionId);
        } else if (mapped?.status === 'needs_follow_up' && mapped.followUpQuestion) {
          nextQuestions = nextQuestions.map((q) =>
            q.id === questionId
              ? {
                  ...q,
                  originalQuestion: q.originalQuestion || q.question,
                  question: mapped.followUpQuestion,
                }
              : q
          );
        }

        let nextItems = prev.items || [];
        if (mapped?.resolved) {
          const targetIds = new Set(
            [mapped.sourceRequirementId, mapped.linkedItemId].filter(Boolean)
          );
          nextItems = nextItems.map((item) => {
            if (!targetIds.has(item.id)) return item;
            const existingCe = Array.isArray(item.clarificationEvidence)
              ? item.clarificationEvidence
              : [];
            const alreadyPresent = existingCe.some(
              (ce) =>
                ce.questionId === mapped.questionId &&
                ce.answer === mapped.answer
            );
            const nextCe = alreadyPresent
              ? existingCe
              : [
                  ...existingCe,
                  {
                    questionId: mapped.questionId,
                    question: mapped.questionText,
                    answer: mapped.answer,
                    answeredAt: mapped.answeredAt,
                  },
                ];
            return {
              ...item,
              clarificationEvidence: nextCe,
              clarifiedByClient: true,
            };
          });
        }

        return {
          ...prev,
          items: nextItems,
          questions: nextQuestions,
          resolvedClarifications: nextResolved,
          clarificationHistory: nextHistory,
        };
      });

      if (mapped?.resolved && !USE_MOCK_DATA) {
        try {
          const updated = await regenerateUpdatedBrief({ sessionId, guestToken });
          applyRegeneratedBrief(updated);
          showToast('Clarification applied and brief updated.');
        } catch (syncErr) {
          setSessionError({
            status: syncErr?.status || null,
            code: syncErr?.code || null,
            message:
              syncErr?.message ||
              'Answer saved, but refreshing the updated brief failed. Click Update Brief to retry.',
          });
        }
      } else if (mapped?.resolved) {
        showToast('Clarification answer recorded.');
      } else if (mapped?.status === 'needs_follow_up') {
        showToast('Follow-up clarification needed — see updated prompt.');
      }

      return response;
    } catch (err) {
      setSessionError({
        status: err?.status || null,
        code: err?.code || null,
        message: err?.message || 'Could not submit clarification answer.',
      });
      return null;
    }
  };

  const handleRegenerateUpdatedBrief = async () => {
    if (!sessionId || isSessionLoading) return;
    if (isSessionExpired(sessionExpiresAt)) {
      setSessionError({
        status: 410,
        code: 'SESSION_EXPIRED',
        message:
          'Your guest clarification session has expired. Start a new brief session to regenerate the brief.',
      });
      return;
    }
    setSessionError(null);
    setIsSessionLoading(true);
    try {
      const updated = await regenerateUpdatedBrief({ sessionId, guestToken });
      applyRegeneratedBrief(updated);
      showToast('Brief updated from clarification session.');
    } catch (err) {
      setSessionError({
        status: err?.status || null,
        code: err?.code || null,
        message: err?.message || 'Could not regenerate updated brief.',
      });
    } finally {
      setIsSessionLoading(false);
    }
  };

  const handleOpenQuestionForItem = (item) => {
    const match = brief.questions.find(
      (q) =>
        q.linkedItemId === item.id ||
        (item.sourceRequirementId && q.linkedItemId === item.sourceRequirementId) ||
        q.sourceRequirementId === item.id
    );
    setActiveTab('questions');
    setFocusedQuestionId(match ? match.id : null);
  };

  return (
    <div id="top" className="relative flex min-h-screen flex-col bg-paper text-ink">
      <PaperGrainOverlay />
      <Header
        hasBrief={hasBrief}
        isCopied={isCopied}
        isExporting={isExportingPdf}
        onNewBrief={handleNewBrief}
        onCopyBrief={handleCopyBrief}
        onExportBrief={handleExportBrief}
      />

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 sm:py-8 lg:px-8">
        <div className={hasBrief ? 'space-y-6' : 'space-y-10'}>
          {exportError && (
            <InlineErrorBanner
              error={exportError}
              onRetry={handleExportBrief}
              retryLabel="Retry PDF download"
              onDismiss={() => setExportError(null)}
            />
          )}
          <RequestComposer
            value={requestText}
            onChange={(nextValue) => {
              setRequestText(nextValue);
              if (error) setError(null);
            }}
            onTryExample={handleTryExample}
            onAnalyze={() => runAnalysis(requestText)}
            onCancel={handleCancel}
            isLoading={isLoading}
            elapsedSeconds={elapsedSeconds}
            error={error}
            onDismissError={() => setError(null)}
            textareaRef={textareaRef}
            compact={hasBrief}
          />

          {hasBrief ? (
            <BriefWorkspace
              projectTitle={projectTitle}
              onChangeProjectTitle={handleChangeProjectTitle}
              projectSummary={projectSummary}
              onChangeProjectSummary={handleChangeProjectSummary}
              originalMessage={originalMessage}
              items={brief.items}
              questions={brief.questions}
              checklist={brief.checklist}
              clarificationHistory={brief.clarificationHistory || []}
              resolvedClarifications={brief.resolvedClarifications || []}
              explicitExclusions={brief.explicitExclusions || []}
              assumptionsAndRisks={brief.assumptionsAndRisks || []}
              projectTimeline={brief.projectTimeline || null}
              activeTab={activeTab}
              onTabChange={setActiveTab}
              itemsFilter={itemsFilter}
              onItemsFilterChange={setItemsFilter}
              focusedQuestionId={focusedQuestionId}
              onClearFocusedQuestion={() => setFocusedQuestionId(null)}
              onOpenQuestionForItem={handleOpenQuestionForItem}
              activeItemId={activeItemId}
              hoveredItemId={hoveredItemId}
              onSelectItem={setActiveItemId}
              onHoverItem={setHoveredItemId}
              onUpdateBriefItem={handleUpdateBriefItem}
              onAddBriefItem={handleAddBriefItem}
              onDeleteBriefItem={handleDeleteBriefItem}
              onAcceptBackendItemUpdate={handleAcceptBackendItemUpdate}
              onDismissItemConflict={handleDismissItemConflict}
              onToggleChecklistItem={handleToggleChecklistItem}
              onUpdateChecklistItem={handleUpdateChecklistItem}
              onAddChecklistItem={handleAddChecklistItem}
              onDeleteChecklistItem={handleDeleteChecklistItem}
              sessionId={sessionId}
              guestToken={guestToken}
              sessionExpiresAt={sessionExpiresAt}
              isSessionExpired={sessionExpired}
              pendingAnswers={pendingAnswers}
              onChangePendingAnswer={handleChangePendingAnswer}
              clarificationResults={clarificationResults}
              isSessionLoading={isSessionLoading}
              sessionError={sessionError}
              onDismissSessionError={() => setSessionError(null)}
              onGenerateSession={handleGenerateSession}
              onEndSession={handleNewBrief}
              onSubmitClarificationAnswer={handleSubmitClarificationAnswer}
              onRegenerateUpdatedBrief={handleRegenerateUpdatedBrief}
            />
          ) : (
            <section
              aria-label="What BriefReady produces"
              className="animate-fade-in space-y-6"
            >
              <div className="flex flex-wrap items-center justify-between gap-4">
                <p className="text-[11px] font-semibold tracking-[0.06em] text-subtle uppercase">
                  Inside a BriefReady document
                </p>

                <button
                  type="button"
                  onClick={handleTryAndAnalyze}
                  disabled={isLoading}
                  className="group inline-flex items-center gap-3 rounded-md border border-rule bg-surface px-3 py-2 text-left transition-all duration-200 rotate-[-1.5deg] hover:rotate-0 hover:-translate-y-0.5 hover:border-ink/40 active:translate-y-0 disabled:opacity-50"
                >
                  <div className="space-y-1 border-r border-rule pr-3">
                    <div className="flex items-center gap-1.5">
                      <span className="h-1.5 w-1.5 rounded-full bg-confirmed" aria-hidden="true" />
                      <span className="h-1 w-7 rounded-full bg-ink/80" />
                    </div>
                    <div className="flex items-center gap-1.5">
                      <span className="h-1.5 w-1.5 rounded-full bg-unclear" aria-hidden="true" />
                      <span className="h-1 w-5 rounded-full bg-muted/60" />
                    </div>
                    <div className="flex items-center gap-1.5">
                      <span className="h-1.5 w-1.5 rounded-full bg-missing" aria-hidden="true" />
                      <span className="h-1 w-6 rounded-full bg-subtle/50" />
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 text-xs font-medium text-ink">
                    <span>Preview sample brief</span>
                    <ArrowUpRight
                      className="h-3.5 w-3.5 text-muted transition-transform duration-150 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-ink"
                      aria-hidden="true"
                    />
                  </div>
                </button>
              </div>

              <div className="grid grid-cols-1 gap-8 md:grid-cols-3 md:gap-10">
                <div className="space-y-2 border-t border-rule pt-4">
                  <div className="flex items-center gap-2 text-muted">
                    <FileText className="h-3.5 w-3.5 text-confirmed" aria-hidden="true" />
                    <h2 className="font-sans text-xs font-semibold tracking-[0.04em] text-ink uppercase">
                      Extracted Items
                    </h2>
                  </div>
                  <p className="text-sm leading-relaxed text-muted">
                    Confirmed, unclear, and missing fields traced to exact source quotes.
                  </p>
                </div>

                <div className="space-y-2 border-t border-rule pt-4">
                  <div className="flex items-center gap-2 text-muted">
                    <HelpCircle className="h-3.5 w-3.5 text-unclear" aria-hidden="true" />
                    <h2 className="font-sans text-xs font-semibold tracking-[0.04em] text-ink uppercase">
                      Clarification Questions
                    </h2>
                  </div>
                  <p className="text-sm leading-relaxed text-muted">
                    Prioritised P1, P2, and P3 follow-ups sorted by blocking impact.
                  </p>
                </div>

                <div className="space-y-2 border-t border-rule pt-4">
                  <div className="flex items-center gap-2 text-muted">
                    <CheckSquare className="h-3.5 w-3.5 text-ink" aria-hidden="true" />
                    <h2 className="font-sans text-xs font-semibold tracking-[0.04em] text-ink uppercase">
                      Deliverables Checklist
                    </h2>
                  </div>
                  <p className="text-sm leading-relaxed text-muted">
                    Editable deliverables and acceptance criteria ready to export.
                  </p>
                </div>
              </div>
            </section>
          )}
        </div>
      </main>

      {toastMessage && (
        <div
          role="status"
          aria-live="polite"
          className="animate-stamp-in fixed right-5 bottom-5 z-40 flex items-center gap-2.5 rounded-md border border-ink/25 bg-surface px-3.5 py-2.5 text-xs font-medium text-ink shadow-[0_2px_10px_rgba(28,25,23,0.08)]"
        >
          <span className="inline-flex h-5 w-5 items-center justify-center rounded-full border border-confirmed-border bg-confirmed-bg text-confirmed">
            <Check className="h-3 w-3" strokeWidth={2.5} aria-hidden="true" />
          </span>
          <span>{toastMessage}</span>
        </div>
      )}

      <footer className="border-t border-rule bg-paper">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2 px-4 py-4 text-xs text-subtle sm:px-6 lg:px-8">
          <span>
            <span className="font-serif text-sm text-ink">BriefReady</span>
            <span className="mx-2 text-rule-strong">·</span>
            No Evidence, No Confirmation.
          </span>
          <span className="font-mono text-[11px]">
            {USE_MOCK_DATA ? 'Mode: sample data (mockBrief.js)' : 'Mode: live API (/api/generate-brief)'}
          </span>
        </div>
      </footer>
    </div>
  );
}
