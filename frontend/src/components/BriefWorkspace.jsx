import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Check, Pencil, X } from 'lucide-react';
import { ClientMessageCard } from './ClientMessageCard.jsx';
import { ExtractedItemsTab } from './ExtractedItemsTab.jsx';
import { ClarificationQuestionsTab } from './ClarificationQuestionsTab.jsx';
import { DeliverablesChecklistTab } from './DeliverablesChecklistTab.jsx';

const TABS = [
  { id: 'items', label: 'Extracted Items', shortLabel: 'Items' },
  { id: 'questions', label: 'Clarification Questions', shortLabel: 'Questions' },
  { id: 'checklist', label: 'Deliverables Checklist', shortLabel: 'Checklist' },
];

export function BriefWorkspace({
  projectTitle,
  onChangeProjectTitle,
  originalMessage,
  items,
  questions,
  checklist,
  activeTab,
  onTabChange,
  activeItemId,
  hoveredItemId,
  onSelectItem,
  onHoverItem,
  onUpdateBriefItem,
  onAddBriefItem,
  onDeleteBriefItem,
  onToggleChecklistItem,
  onUpdateChecklistItem,
  onAddChecklistItem,
  onDeleteChecklistItem,
  sessionId = null,
  clarificationResults = {},
  isSessionLoading = false,
  sessionError = null,
  onDismissSessionError,
  onGenerateSession,
  onSubmitClarificationAnswer,
  onRegenerateUpdatedBrief,
}) {
  const [isEditingTitle, setIsEditingTitle] = useState(false);
  const [titleDraft, setTitleDraft] = useState(projectTitle);
  const [pulsedItemId, setPulsedItemId] = useState(null);
  const [indicator, setIndicator] = useState({ left: 0, width: 0, ready: false });

  const tablistRef = useRef(null);
  const tabRefs = useRef({});
  const pulseTimerRef = useRef(null);

  const highlightedItemId = hoveredItemId || activeItemId;

  const counts = {
    items: items.length,
    questions: questions.length,
    checklist: checklist.length,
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
  }, [measureIndicator, counts.items, counts.questions, counts.checklist]);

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

  const commitTitle = () => {
    const trimmed = titleDraft.trim();
    if (trimmed) {
      onChangeProjectTitle(trimmed);
    } else {
      setTitleDraft(projectTitle);
    }
    setIsEditingTitle(false);
  };

  return (
    <section aria-label="Structured brief workspace" className="space-y-6">
      {/* Main brief title — only heading (besides BriefReady wordmark) using Instrument Serif */}
      <div className="animate-fade-up-1 flex flex-wrap items-baseline justify-between gap-3">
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
            {TABS.map((tab) => {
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
                  onClick={() => onTabChange(tab.id)}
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
            {activeTab === 'items' && (
              <ExtractedItemsTab
                items={items}
                originalMessage={originalMessage}
                activeItemId={highlightedItemId}
                pulsedItemId={pulsedItemId}
                onSelectItem={onSelectItem}
                onHoverItem={onHoverItem}
                onUpdateItem={onUpdateBriefItem}
                onAddItem={onAddBriefItem}
                onDeleteItem={onDeleteBriefItem}
              />
            )}

            {activeTab === 'questions' && (
              <ClarificationQuestionsTab
                questions={questions}
                sessionId={sessionId}
                clarificationResults={clarificationResults}
                isSessionLoading={isSessionLoading}
                sessionError={sessionError}
                onDismissSessionError={onDismissSessionError}
                onGenerateSession={onGenerateSession}
                onSubmitAnswer={onSubmitClarificationAnswer}
                onRegenerateBrief={onRegenerateUpdatedBrief}
              />
            )}

            {activeTab === 'checklist' && (
              <DeliverablesChecklistTab
                checklist={checklist}
                onToggleItem={onToggleChecklistItem}
                onUpdateItem={onUpdateChecklistItem}
                onAddItem={onAddChecklistItem}
                onDeleteItem={onDeleteChecklistItem}
              />
            )}
          </div>
        </div>
      </div>
    </section>
  );
}
