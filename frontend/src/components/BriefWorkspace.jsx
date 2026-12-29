import React, { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { AlertCircle, Check, HelpCircle, MessageSquare, Pencil, RotateCcw, ShieldAlert, X } from 'lucide-react';
import { ClientMessageCard } from './ClientMessageCard.jsx';
import { ProjectScopeTab } from './ProjectScopeTab.jsx';
import { ExtractedItemsTab } from './ExtractedItemsTab.jsx';
import { ClarificationQuestionsTab } from './ClarificationQuestionsTab.jsx';
import { ClientDecisionsTab } from './ClientDecisionsTab.jsx';
import { DeliverablesChecklistTab } from './DeliverablesChecklistTab.jsx';
import { AssumptionsRisksTab } from './AssumptionsRisksTab.jsx';
import { StatusMicroIcon } from './EditorialVisuals.jsx';

const TABS = [
  { id: 'scope', label: 'Project Scope', shortLabel: 'Scope' },
  { id: 'items', label: 'Extracted Items', shortLabel: 'Items' },
  { id: 'questions', label: 'Clarification Questions', shortLabel: 'Questions' },
  { id: 'decisions', label: 'Client Decisions', shortLabel: 'Decisions' },
  { id: 'checklist', label: 'Deliverables Checklist', shortLabel: 'Checklist' },
  { id: 'risks', label: 'Assumptions & Risks', shortLabel: 'Risks' },
];

export function BriefWorkspace({
  projectTitle,
  onChangeProjectTitle,
  projectSummary = '',
  onChangeProjectSummary,
  originalMessage,
  items,
  questions,
  checklist,
  clarificationHistory = [],
  resolvedClarifications = [],
  explicitExclusions = [],
  assumptionsAndRisks = [],
  projectTimeline = null,
  activeTab,
  onTabChange,
  itemsFilter = 'all',
  onItemsFilterChange,
  focusedQuestionId = null,
  onClearFocusedQuestion,
  onOpenQuestionForItem,
  activeItemId,
  hoveredItemId,
  onSelectItem,
  onHoverItem,
  onUpdateBriefItem,
  onAddBriefItem,
  onDeleteBriefItem,
  onAcceptBackendItemUpdate,
  onDismissItemConflict,
  onToggleChecklistItem,
  onUpdateChecklistItem,
  onAddChecklistItem,
  onDeleteChecklistItem,
  sessionId = null,
  guestToken = null,
  sessionExpiresAt = null,
  isSessionExpired = false,
  pendingAnswers = {},
  onChangePendingAnswer,
  clarificationResults = {},
  isSessionLoading = false,
  sessionError = null,
  onDismissSessionError,
  onGenerateSession,
  onEndSession,
  onSubmitClarificationAnswer,
  onRegenerateUpdatedBrief,
}) {
  const [isEditingTitle, setIsEditingTitle] = useState(false);
  const [titleDraft, setTitleDraft] = useState(projectTitle);
  const [isEditingSummary, setIsEditingSummary] = useState(false);
  const [summaryDraft, setSummaryDraft] = useState(projectSummary);
  const [pulsedItemId, setPulsedItemId] = useState(null);
  const [indicator, setIndicator] = useState({ left: 0, width: 0, ready: false });

  const tablistRef = useRef(null);
  const tabRefs = useRef({});
  const pulseTimerRef = useRef(null);

  useEffect(() => {
    setTitleDraft(projectTitle);
    setIsEditingTitle(false);
  }, [projectTitle, sessionId]);

  useEffect(() => {
    setSummaryDraft(projectSummary);
    setIsEditingSummary(false);
  }, [projectSummary, sessionId]);

  const highlightedItemId = hoveredItemId || activeItemId;

  const itemSummary = useMemo(() => {
    const stats = { confirmed: 0, unclear: 0, missing: 0 };
    for (const item of items) {
      if (stats[item.status] !== undefined) {
        stats[item.status] += 1;
      }
    }
    return stats;
  }, [items]);

  const questionStats = useMemo(() => {
    let unresolved = 0;
    let p1Unresolved = 0;
    let readyToApply = 0;
    for (const q of questions) {
      const state = clarificationResults[q.id];
      if (state?.resolved) {
        readyToApply += 1;
      } else {
        unresolved += 1;
        if (q.priority === 'P1') {
          p1Unresolved += 1;
        }
      }
    }
    return { unresolved, p1Unresolved, readyToApply };
  }, [questions, clarificationResults]);

  const deliverablesCount = useMemo(
    () =>
      checklist.filter(
        (entry) =>
          (entry.kind || 'deliverable') === 'deliverable' &&
          entry.checklistSection !== 'acceptance_criteria'
      ).length,
    [checklist]
  );

  const checklistDoneCount = useMemo(
    () => checklist.filter((entry) => entry.done).length,
    [checklist]
  );

  const clarityPercent = useMemo(() => {
    const total = items.length;
    if (total === 0) return questions.length === 0 ? 100 : 0;
    return Math.round((itemSummary.confirmed / total) * 100);
  }, [items.length, itemSummary.confirmed, questions.length]);

  const decisionsCount =
    clarificationHistory.length > 0
      ? clarificationHistory.length
      : resolvedClarifications.length;

  const counts = {
    scope: items.length + explicitExclusions.length,
    items: items.length,
    questions: questions.length,
    decisions: decisionsCount,
    checklist: checklist.length,
    risks: assumptionsAndRisks.length,
  };

  const measureIndicator = useCallback(() => {
    const activeButton = tabRefs.current[activeTab];
    const container = tablistRef.current;
    if (!activeButton || !container) return;
    setIndicator({
      left: activeButton.offsetLeft,
      width: activeButton.offsetWidth,
      ready: true,
    });
  }, [activeTab]);

  useLayoutEffect(() => {
    measureIndicator();
  }, [
    measureIndicator,
    counts.scope,
    counts.items,
    counts.questions,
    counts.decisions,
    counts.checklist,
    counts.risks,
  ]);

  useEffect(() => {
    const container = tablistRef.current;
    if (!container || typeof ResizeObserver === 'undefined') {
      window.addEventListener('resize', measureIndicator);
      return () => window.removeEventListener('resize', measureIndicator);
    }

    const observer = new ResizeObserver(measureIndicator);
    observer.observe(container);
    Object.values(tabRefs.current).forEach((el) => el && observer.observe(el));
    window.addEventListener('resize', measureIndicator);

    return () => {
      observer.disconnect();
      window.removeEventListener('resize', measureIndicator);
    };
  }, [measureIndicator]);

  useEffect(() => {
    return () => {
      if (pulseTimerRef.current) {
        window.clearTimeout(pulseTimerRef.current);
      }
    };
  }, []);

  const handleMessageItemSelect = (itemId) => {
    onSelectItem(itemId);
    if (activeTab !== 'items') {
      onTabChange('items');
    }
    if (itemsFilter !== 'all' && onItemsFilterChange) {
      const targetItem = items.find((item) => item.id === itemId);
      if (targetItem && targetItem.status !== itemsFilter) {
        onItemsFilterChange('all');
      }
    }
    if (pulseTimerRef.current) {
      window.clearTimeout(pulseTimerRef.current);
    }
    setPulsedItemId(null);
    window.setTimeout(() => {
      const target = document.getElementById(`extracted-${itemId}`);
      if (target) {
        target.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
      setPulsedItemId(itemId);
      pulseTimerRef.current = window.setTimeout(() => {
        setPulsedItemId((prev) => (prev === itemId ? null : prev));
      }, 1150);
    }, 60);
  };

  const handleLocateEvidence = (itemId) => {
    onSelectItem(itemId);
    window.setTimeout(() => {
      const marks = document.querySelectorAll('mark[data-item-id]');
      for (const mark of marks) {
        const related = (mark.getAttribute('data-related-ids') || '').split(',');
        if (mark.getAttribute('data-item-id') === itemId || related.includes(itemId)) {
          mark.scrollIntoView({ behavior: 'smooth', block: 'center' });
          break;
        }
      }
    }, 30);
  };

  const commitTitle = () => {
    const trimmed = titleDraft.trim();
    if (trimmed) {
      onChangeProjectTitle(trimmed);
    } else {
      setTitleDraft(projectTitle);
    }
    setIsEditingTitle(false);
  };

  const commitSummary = () => {
    const trimmed = summaryDraft.trim();
    if (onChangeProjectSummary) {
      onChangeProjectSummary(trimmed);
    }
    setIsEditingSummary(false);
  };

  const jumpToItemsStatus = (status) => {
    onTabChange('items');
    if (onItemsFilterChange) {
      onItemsFilterChange(status);
    }
  };

  const handleTabKeyDown = (event, currentIndex) => {
    let nextIndex = null;
    if (event.key === 'ArrowRight') {
      nextIndex = (currentIndex + 1) % TABS.length;
    } else if (event.key === 'ArrowLeft') {
      nextIndex = (currentIndex - 1 + TABS.length) % TABS.length;
    } else if (event.key === 'Home') {
      nextIndex = 0;
    } else if (event.key === 'End') {
      nextIndex = TABS.length - 1;
    }
    if (nextIndex !== null) {
      event.preventDefault();
      const nextTab = TABS[nextIndex];
      onTabChange(nextTab.id);
      tabRefs.current[nextTab.id]?.focus();
    }
  };

  return (
    <section aria-label="Structured brief workspace" className="space-y-6">
      {/* Main brief title & summary */}
      <div className="animate-fade-up-1 space-y-3">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <div className="min-w-0 flex-1">
            {isEditingTitle ? (
              <div className="flex max-w-xl items-center gap-2">
                <input
                  type="text"
                  value={titleDraft}
                  onChange={(event) => setTitleDraft(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter') {
                      event.preventDefault();
                      commitTitle();
                    } else if (event.key === 'Escape') {
                      setTitleDraft(projectTitle);
                      setIsEditingTitle(false);
                    }
                  }}
                  autoFocus
                  aria-label="Project brief title"
                  className="h-11 flex-1 border-b border-ink bg-transparent px-1 font-serif text-[32px] leading-none text-ink focus:outline-none sm:text-[38px]"
                />
                <button
                  type="button"
                  onClick={commitTitle}
                  aria-label="Save project title"
                  className="inline-flex h-8 w-8 items-center justify-center rounded text-confirmed hover:bg-paper-subtle"
                >
                  <Check className="h-4 w-4" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setTitleDraft(projectTitle);
                    setIsEditingTitle(false);
                  }}
                  aria-label="Cancel title edit"
                  className="inline-flex h-8 w-8 items-center justify-center rounded text-muted hover:bg-paper-subtle hover:text-ink"
                >
                  <X className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>
            ) : (
              <div className="group flex items-center gap-2.5">
                <h1 className="truncate font-serif text-[32px] leading-[1.08] tracking-[-0.015em] text-ink sm:text-[40px]">
                  {projectTitle}
                </h1>
                <button
                  type="button"
                  onClick={() => {
                    setTitleDraft(projectTitle);
                    setIsEditingTitle(true);
                  }}
                  aria-label="Edit project title"
                  className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded text-subtle transition-colors hover:bg-paper-subtle hover:text-ink"
                >
                  <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            )}
          </div>

          {sessionId && (
            <div className="flex flex-wrap items-center gap-2 text-[11px] text-subtle">
              <span
                className="inline-flex items-center gap-1.5 rounded border border-rule bg-surface px-2 py-0.5 font-mono text-muted"
                title={
                  sessionExpiresAt
                    ? `Session ${sessionId} · Guest token ${guestToken ? 'active' : 'missing'} · Expires ${sessionExpiresAt}`
                    : `Session ${sessionId}`
                }
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    isSessionExpired ? 'bg-missing' : 'bg-confirmed'
                  }`}
                  aria-hidden="true"
                />
                <span>{sessionId}</span>
              </span>
              {guestToken && (
                <span className="font-medium text-muted">
                  {isSessionExpired ? 'Session expired' : 'Guest session'}
                </span>
              )}
              {projectTimeline?.delivery_timeframe && (
                <>
                  <span className="text-rule-strong">·</span>
                  <span className="font-medium text-ink">
                    Timeline: {projectTimeline.delivery_timeframe}
                  </span>
                </>
              )}
              {onEndSession && (
                <>
                  <span className="text-rule-strong">·</span>
                  <button
                    type="button"
                    onClick={onEndSession}
                    className="font-medium text-muted underline decoration-rule-strong underline-offset-4 transition-colors hover:text-ink hover:decoration-ink"
                  >
                    End session
                  </button>
                </>
              )}
            </div>
          )}
        </div>

        {isSessionExpired && (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-missing-border border-l-[3px] border-l-missing bg-surface px-4 py-3 text-xs"
          >
            <div className="flex items-start gap-2.5">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-missing" aria-hidden="true" />
              <div className="space-y-0.5">
                <p className="font-medium text-missing">Guest session expired</p>
                <p className="text-muted">
                  Your original request and local brief edits were preserved, but backend clarification updates require a new session.
                </p>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {onGenerateSession && (
                <button
                  type="button"
                  onClick={onGenerateSession}
                  disabled={isSessionLoading}
                  className="inline-flex h-8 items-center gap-1.5 rounded-md bg-ink px-3 text-xs font-medium text-white hover:bg-[#2E2A27] disabled:opacity-50"
                >
                  <RotateCcw className="h-3 w-3" aria-hidden="true" />
                  <span>{isSessionLoading ? 'Starting…' : 'Start new brief session'}</span>
                </button>
              )}
              {onEndSession && (
                <button
                  type="button"
                  onClick={onEndSession}
                  className="inline-flex h-8 items-center rounded-md border border-rule bg-surface px-3 text-xs font-medium text-ink hover:border-rule-strong"
                >
                  Discard & start fresh
                </button>
              )}
            </div>
          </div>
        )}

        {(projectSummary || isEditingSummary) && (
          <div className="max-w-3xl">
            {isEditingSummary ? (
              <div className="flex items-start gap-2">
                <textarea
                  rows={2}
                  value={summaryDraft}
                  onChange={(event) => setSummaryDraft(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === 'Escape') {
                      setSummaryDraft(projectSummary);
                      setIsEditingSummary(false);
                    }
                  }}
                  autoFocus
                  aria-label="Project brief summary"
                  className="w-full resize-y border-b border-ink bg-transparent px-1 py-1 text-sm leading-relaxed text-ink focus:outline-none"
                />
                <button
                  type="button"
                  onClick={commitSummary}
                  aria-label="Save project summary"
                  className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded text-confirmed hover:bg-paper-subtle"
                >
                  <Check className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setSummaryDraft(projectSummary);
                    setIsEditingSummary(false);
                  }}
                  aria-label="Cancel summary edit"
                  className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded text-muted hover:bg-paper-subtle hover:text-ink"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            ) : (
              <div className="group flex items-start gap-2">
                <p className="text-sm leading-relaxed text-muted">
                  {projectSummary}
                </p>
                {onChangeProjectSummary && (
                  <button
                    type="button"
                    onClick={() => {
                      setSummaryDraft(projectSummary);
                      setIsEditingSummary(true);
                    }}
                    aria-label="Edit project summary"
                    className="mt-0.5 inline-flex h-6 w-6 shrink-0 items-center justify-center rounded text-subtle opacity-100 transition-opacity hover:bg-paper-subtle hover:text-ink sm:opacity-0 sm:group-focus-within:opacity-100 sm:group-hover:opacity-100"
                  >
                    <Pencil className="h-3 w-3" aria-hidden="true" />
                  </button>
                )}
              </div>
            )}
          </div>
        )}

        {/* Scope Summary: live dynamic counts reflecting all edits */}
        <div
          aria-label="Scope summary"
          className="space-y-3 border-y border-rule py-3.5"
        >
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-5">
            <button
              type="button"
              onClick={() => jumpToItemsStatus('confirmed')}
              className="flex flex-col rounded border border-confirmed-border bg-confirmed-bg px-3 py-2 text-left transition-opacity hover:opacity-85"
            >
              <span className="font-mono text-lg font-semibold leading-tight text-confirmed tabular-nums">
                {itemSummary.confirmed}
              </span>
              <span className="mt-0.5 text-[11px] font-medium text-confirmed">
                Confirmed requirements
              </span>
            </button>

            <button
              type="button"
              onClick={() => jumpToItemsStatus('unclear')}
              className="flex flex-col rounded border border-unclear-border bg-unclear-bg px-3 py-2 text-left transition-opacity hover:opacity-85"
            >
              <span className="font-mono text-lg font-semibold leading-tight text-unclear tabular-nums">
                {itemSummary.unclear}
              </span>
              <span className="mt-0.5 text-[11px] font-medium text-unclear">
                Unresolved requirements
              </span>
            </button>

            <button
              type="button"
              onClick={() => jumpToItemsStatus('missing')}
              className="flex flex-col rounded border border-missing-border bg-missing-bg px-3 py-2 text-left transition-opacity hover:opacity-85"
            >
              <span className="font-mono text-lg font-semibold leading-tight text-missing tabular-nums">
                {itemSummary.missing}
              </span>
              <span className="mt-0.5 text-[11px] font-medium text-missing">
                Missing decisions
              </span>
            </button>

            <button
              type="button"
              onClick={() => onTabChange('checklist')}
              className="flex flex-col rounded border border-rule bg-surface px-3 py-2 text-left transition-colors hover:border-rule-strong"
            >
              <span className="font-mono text-lg font-semibold leading-tight text-ink tabular-nums">
                {deliverablesCount}
              </span>
              <span className="mt-0.5 text-[11px] font-medium text-muted">
                Deliverables
              </span>
            </button>

            <button
              type="button"
              onClick={() => onTabChange('questions')}
              className={`col-span-2 flex flex-col rounded border px-3 py-2 text-left transition-opacity hover:opacity-85 sm:col-span-1 ${
                questionStats.p1Unresolved > 0
                  ? 'border-missing-border bg-missing-bg'
                  : questionStats.unresolved > 0
                    ? 'border-unclear-border bg-unclear-bg'
                    : 'border-confirmed-border bg-confirmed-bg'
              }`}
            >
              <span
                className={`font-mono text-lg font-semibold leading-tight tabular-nums ${
                  questionStats.p1Unresolved > 0
                    ? 'text-missing'
                    : questionStats.unresolved > 0
                      ? 'text-unclear'
                      : 'text-confirmed'
                }`}
              >
                {questionStats.unresolved}
              </span>
              <span
                className={`mt-0.5 text-[11px] font-medium ${
                  questionStats.p1Unresolved > 0
                    ? 'text-missing'
                    : questionStats.unresolved > 0
                      ? 'text-unclear'
                      : 'text-confirmed'
                }`}
              >
                Pending questions{questionStats.p1Unresolved > 0 ? ` (${questionStats.p1Unresolved} P1)` : ''}
              </span>
            </button>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
              <button
                type="button"
                onClick={() => onTabChange('scope')}
                className="inline-flex items-center gap-1 font-medium text-ink underline decoration-rule-strong underline-offset-4 hover:decoration-ink"
              >
                <span>View organized scope</span>
              </button>
              {decisionsCount > 0 && (
                <>
                  <span className="text-rule-strong">·</span>
                  <button
                    type="button"
                    onClick={() => onTabChange('decisions')}
                    className="inline-flex items-center gap-1 font-medium text-ink hover:underline"
                  >
                    <MessageSquare className="h-3 w-3 text-confirmed" aria-hidden="true" />
                    <span>
                      {decisionsCount} Client {decisionsCount === 1 ? 'Decision' : 'Decisions'}
                    </span>
                  </button>
                </>
              )}
              {assumptionsAndRisks.length > 0 && (
                <>
                  <span className="text-rule-strong">·</span>
                  <button
                    type="button"
                    onClick={() => onTabChange('risks')}
                    className="inline-flex items-center gap-1 font-medium text-ink hover:underline"
                  >
                    <ShieldAlert className="h-3 w-3 text-unclear" aria-hidden="true" />
                    <span>{assumptionsAndRisks.length} Assumptions & Risks</span>
                  </button>
                </>
              )}
            </div>

            <div className="flex w-full items-center gap-3 sm:w-auto sm:min-w-[220px]">
              <div className="flex-1 space-y-1">
                <div className="flex items-center justify-between gap-3 text-[11px]">
                  <span className="font-medium text-muted">Brief clarity</span>
                  <span className="font-mono text-ink tabular-nums">
                    {clarityPercent}% · {checklistDoneCount}/{checklist.length} checked
                  </span>
                </div>
                <div className="h-[3px] w-full overflow-hidden rounded-full bg-rule">
                  <div
                    className="h-full rounded-full bg-confirmed transition-all duration-300 ease-out"
                    style={{ width: `${clarityPercent}%` }}
                  />
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* True 38% / 62% editorial split directly on #F7F5F0 with hairline divider */}
      <div className="grid grid-cols-1 gap-10 lg:grid-cols-[minmax(0,38fr)_minmax(0,62fr)] lg:items-start lg:gap-0">
        <div className="animate-fade-up-2 lg:sticky lg:top-24 lg:self-start lg:pr-10">
          <ClientMessageCard
            originalMessage={originalMessage}
            items={items}
            activeItemId={highlightedItemId}
            onSelectItem={handleMessageItemSelect}
            onHoverItem={onHoverItem}
          />
        </div>

        <div className="animate-fade-up-3 min-w-0 lg:border-l lg:border-rule lg:pl-10">
          <div
            ref={tablistRef}
            role="tablist"
            aria-label="Brief sections"
            className="relative mb-6 flex gap-1 overflow-x-auto border-b border-rule sm:gap-2"
          >
            {TABS.map((tab, tabIndex) => {
              const isSelected = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  ref={(node) => {
                    tabRefs.current[tab.id] = node;
                  }}
                  type="button"
                  role="tab"
                  id={`tab-${tab.id}`}
                  aria-selected={isSelected}
                  aria-controls={`panel-${tab.id}`}
                  tabIndex={isSelected ? 0 : -1}
                  onClick={() => onTabChange(tab.id)}
                  onKeyDown={(event) => handleTabKeyDown(event, tabIndex)}
                  className={`relative inline-flex shrink-0 items-center gap-1.5 px-2.5 pb-3 pt-1 font-sans text-[13px] font-medium whitespace-nowrap transition-colors duration-200 focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-ink sm:gap-2 sm:px-3 ${
                    isSelected ? 'text-ink' : 'text-muted hover:text-ink'
                  }`}
                >
                  <span className="hidden sm:inline">{tab.label}</span>
                  <span className="sm:hidden">{tab.shortLabel}</span>
                  <span
                    className={`font-mono text-[11px] leading-none tabular-nums transition-colors duration-200 ${
                      isSelected ? 'text-ink' : 'text-subtle'
                    }`}
                  >
                    {counts[tab.id]}
                  </span>
                  {tab.id === 'questions' && questionStats.unresolved > 0 && (
                    <span
                      className={`rounded-full px-1.5 py-0.5 font-mono text-[10px] leading-none ${
                        questionStats.p1Unresolved > 0
                          ? 'bg-missing-bg text-missing'
                          : 'bg-unclear-bg text-unclear'
                      }`}
                    >
                      {questionStats.unresolved} open
                    </span>
                  )}
                </button>
              );
            })}

            <span
              aria-hidden="true"
              className="pointer-events-none absolute bottom-0 left-0 h-[1.5px] bg-ink motion-reduce:transition-none"
              style={{
                width: `${indicator.width}px`,
                transform: `translateX(${indicator.left}px)`,
                opacity: indicator.ready ? 1 : 0,
                transition: indicator.ready
                  ? 'transform 280ms cubic-bezier(0.22, 1, 0.36, 1), width 280ms cubic-bezier(0.22, 1, 0.36, 1)'
                  : 'none',
              }}
            />
          </div>

          <div
            role="tabpanel"
            id={`panel-${activeTab}`}
            aria-labelledby={`tab-${activeTab}`}
          >
            {activeTab === 'scope' && (
              <ProjectScopeTab
                items={items}
                explicitExclusions={explicitExclusions}
                questions={questions}
                onSelectRequirement={handleMessageItemSelect}
                onOpenQuestion={(qId) => {
                  onTabChange('questions');
                  if (onOpenQuestionForItem) {
                    const matchedQ = questions.find((q) => q.id === qId);
                    if (matchedQ?.linkedItemId) {
                      onOpenQuestionForItem({ id: matchedQ.linkedItemId });
                    }
                  }
                }}
              />
            )}

            {activeTab === 'items' && (
              <ExtractedItemsTab
                items={items}
                questions={questions}
                clarificationHistory={clarificationHistory}
                resolvedClarifications={resolvedClarifications}
                originalMessage={originalMessage}
                activeFilter={itemsFilter}
                onFilterChange={onItemsFilterChange}
                activeItemId={highlightedItemId}
                pulsedItemId={pulsedItemId}
                onSelectItem={onSelectItem}
                onLocateEvidence={handleLocateEvidence}
                onHoverItem={onHoverItem}
                onUpdateItem={onUpdateBriefItem}
                onAddItem={onAddBriefItem}
                onDeleteItem={onDeleteBriefItem}
                onAcceptBackendUpdate={onAcceptBackendItemUpdate}
                onDismissConflict={onDismissItemConflict}
                onOpenQuestionForItem={onOpenQuestionForItem}
              />
            )}

            {activeTab === 'questions' && (
              <ClarificationQuestionsTab
                questions={questions}
                resolvedClarifications={resolvedClarifications}
                focusedQuestionId={focusedQuestionId}
                onClearFocusedQuestion={onClearFocusedQuestion}
                onOpenDecisions={() => onTabChange('decisions')}
                sessionId={sessionId}
                isSessionExpired={isSessionExpired}
                pendingAnswers={pendingAnswers}
                onChangePendingAnswer={onChangePendingAnswer}
                clarificationResults={clarificationResults}
                isSessionLoading={isSessionLoading}
                sessionError={sessionError}
                onDismissSessionError={onDismissSessionError}
                onGenerateSession={onGenerateSession}
                onSubmitAnswer={onSubmitClarificationAnswer}
                onRegenerateBrief={onRegenerateUpdatedBrief}
              />
            )}

            {activeTab === 'decisions' && (
              <ClientDecisionsTab
                clarificationHistory={clarificationHistory}
                resolvedClarifications={resolvedClarifications}
                items={items}
                onSelectRequirement={handleMessageItemSelect}
              />
            )}

            {activeTab === 'checklist' && (
              <DeliverablesChecklistTab
                checklist={checklist}
                pendingItems={items}
                questions={questions}
                onOpenQuestion={(qId) => {
                  onTabChange('questions');
                  if (onOpenQuestionForItem) {
                    const matchedQ = questions.find((q) => q.id === qId);
                    if (matchedQ?.linkedItemId) {
                      onOpenQuestionForItem({ id: matchedQ.linkedItemId });
                    }
                  }
                }}
                onToggleItem={onToggleChecklistItem}
                onUpdateItem={onUpdateChecklistItem}
                onAddItem={onAddChecklistItem}
                onDeleteItem={onDeleteChecklistItem}
              />
            )}

            {activeTab === 'risks' && (
              <AssumptionsRisksTab assumptionsAndRisks={assumptionsAndRisks} />
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
