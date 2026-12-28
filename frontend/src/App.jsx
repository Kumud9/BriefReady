import React, { useEffect, useRef, useState } from 'react';
import { ArrowUpRight, Check, CheckSquare, FileText, HelpCircle } from 'lucide-react';
import { EXAMPLE_REQUEST, REQUEST_TIMEOUT_MS } from './data/mockBrief.js';
import {
  analyzeBriefRequest,
  generateFinalBrief,
  regenerateUpdatedBrief,
  submitClarificationAnswer,
  USE_MOCK_DATA,
} from './services/briefApi.js';
import {
  downloadBriefMarkdown,
  formatBriefAsMarkdown,
} from './utils/exportBrief.js';
import { normalizeBriefItems } from './utils/highlightEvidence.js';
import { Header } from './components/Header.jsx';
import { RequestComposer } from './components/RequestComposer.jsx';
import { BriefWorkspace } from './components/BriefWorkspace.jsx';
import { PaperGrainOverlay } from './components/EditorialVisuals.jsx';

const EMPTY_BRIEF = {
  items: [],
  questions: [],
  checklist: [],
};

const DEFAULT_PROJECT_TITLE = 'Untitled Project Brief';

export default function App() {
  const [requestText, setRequestText] = useState('');
  const [projectTitle, setProjectTitle] = useState(DEFAULT_PROJECT_TITLE);
  const [originalMessage, setOriginalMessage] = useState('');
  const [brief, setBrief] = useState(EMPTY_BRIEF);
  const [hasBrief, setHasBrief] = useState(false);

  const [activeTab, setActiveTab] = useState('items');
  const [activeItemId, setActiveItemId] = useState(null);
  const [hoveredItemId, setHoveredItemId] = useState(null);

  const [isLoading, setIsLoading] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);
  const [error, setError] = useState(null);
  const [sessionId, setSessionId] = useState(null);
  const [guestToken, setGuestToken] = useState(null);
  const [clarificationResults, setClarificationResults] = useState({});
  const [isSessionLoading, setIsSessionLoading] = useState(false);
  const [sessionError, setSessionError] = useState(null);
  const [isCopied, setIsCopied] = useState(false);
  const [copyToastVisible, setCopyToastVisible] = useState(false);

  const abortControllerRef = useRef(null);
  const textareaRef = useRef(null);
  const timerRef = useRef(null);
  const toastTimerRef = useRef(null);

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
      const result = await analyzeBriefRequest(trimmed, {
        signal: controller.signal,
      });

      const verifiedItems = normalizeBriefItems(result.items, trimmed);
      const inferredType = verifiedItems.find(
        (item) => item.status === 'confirmed' && item.value && item.value !== 'To be confirmed'
      );

      setOriginalMessage(trimmed);
      setProjectTitle(
        inferredType ? `${inferredType.value} Project Brief` : DEFAULT_PROJECT_TITLE
      );
      setBrief({
        ...result,
        items: verifiedItems,
      });
      setSessionId(null);
      setGuestToken(null);
      setClarificationResults({});
      setSessionError(null);
      setHasBrief(true);
      setActiveTab('items');
      setActiveItemId(null);
      setHoveredItemId(null);
    } catch (err) {
      if (err?.name === 'AbortError') {
        return;
      }
      setError({
        status: err?.status || null,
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
    setRequestText('');
    setProjectTitle(DEFAULT_PROJECT_TITLE);
    setOriginalMessage('');
    setBrief(EMPTY_BRIEF);
    setHasBrief(false);
    setSessionId(null);
    setGuestToken(null);
    setClarificationResults({});
    setSessionError(null);
    setActiveTab('items');
    setActiveItemId(null);
    setHoveredItemId(null);
    setError(null);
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
      originalMessage,
      items: brief.items,
      questions: brief.questions,
      checklist: brief.checklist,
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
    setCopyToastVisible(true);
    window.setTimeout(() => setIsCopied(false), 1800);
    if (toastTimerRef.current) {
      window.clearTimeout(toastTimerRef.current);
    }
    toastTimerRef.current = window.setTimeout(() => {
      setCopyToastVisible(false);
    }, 2500);
  };

  const handleExportBrief = () => {
    if (!hasBrief) return;
    downloadBriefMarkdown({
      projectTitle,
      originalMessage,
      items: brief.items,
      questions: brief.questions,
      checklist: brief.checklist,
    });
  };

  const handleUpdateBriefItem = (itemId, updatedItem) => {
    setBrief((prev) => ({
      ...prev,
      items: normalizeBriefItems(
        prev.items.map((item) => (item.id === itemId ? { ...item, ...updatedItem } : item)),
        originalMessage
      ),
    }));
  };

  const handleAddBriefItem = (draft) => {
    const newItem = {
      ...draft,
      id: `item-${Date.now()}`,
      source: 'user',
    };
    setBrief((prev) => ({
      ...prev,
      items: normalizeBriefItems([...prev.items, newItem], originalMessage),
    }));
  };

  const handleDeleteBriefItem = (itemId) => {
    setBrief((prev) => ({
      ...prev,
      items: prev.items.filter((item) => item.id !== itemId),
    }));
    if (activeItemId === itemId) setActiveItemId(null);
    if (hoveredItemId === itemId) setHoveredItemId(null);
  };

  const handleToggleChecklistItem = (itemId) => {
    setBrief((prev) => ({
      ...prev,
      checklist: prev.checklist.map((entry) =>
        entry.id === itemId ? { ...entry, done: !entry.done } : entry
      ),
    }));
  };

  const handleUpdateChecklistItem = (itemId, nextText) => {
    setBrief((prev) => ({
      ...prev,
      checklist: prev.checklist.map((entry) =>
        entry.id === itemId ? { ...entry, text: nextText } : entry
      ),
    }));
  };

  const handleAddChecklistItem = (text, kind = 'deliverable') => {
    const newEntry = {
      id: `chk-${Date.now()}`,
      kind,
      text,
      category: 'Custom',
      statusLabel: kind === 'acceptance' ? 'To be confirmed' : undefined,
      done: false,
    };
    setBrief((prev) => ({
      ...prev,
      checklist: [...prev.checklist, newEntry],
    }));
  };

  const handleDeleteChecklistItem = (itemId) => {
    setBrief((prev) => ({
      ...prev,
      checklist: prev.checklist.filter((entry) => entry.id !== itemId),
    }));
  };

  const handleGenerateSession = async () => {
    if (!originalMessage.trim() || isSessionLoading) return;
    setSessionError(null);
    setIsSessionLoading(true);
    try {
      const generated = await generateFinalBrief(originalMessage);
      setSessionId(generated.sessionId);
      setGuestToken(generated.guestToken);
      setClarificationResults({});
      if (generated.projectTitle) {
        setProjectTitle(generated.projectTitle);
      }
      setBrief({
        items: normalizeBriefItems(generated.items, originalMessage),
        questions: generated.questions,
        checklist: generated.checklist,
      });
    } catch (err) {
      setSessionError({
        status: err?.status || null,
        message: err?.message || 'Could not generate brief session.',
      });
    } finally {
      setIsSessionLoading(false);
    }
  };

  const handleSubmitClarificationAnswer = async (questionId, answer) => {
    if (!sessionId) return null;
    setSessionError(null);
    try {
      const response = await submitClarificationAnswer({
        sessionId,
        questionId,
        answer,
        guestToken,
      });
      setClarificationResults((prev) => ({
        ...prev,
        [questionId]: response,
      }));
      return response;
    } catch (err) {
      setSessionError({
        status: err?.status || null,
        message: err?.message || 'Could not submit clarification answer.',
      });
      return null;
    }
  };

  const handleRegenerateUpdatedBrief = async () => {
    if (!sessionId || isSessionLoading) return;
    setSessionError(null);
    setIsSessionLoading(true);
    try {
      const updated = await regenerateUpdatedBrief({ sessionId, guestToken });
      if (updated.projectTitle) {
        setProjectTitle(updated.projectTitle);
      }
      setBrief({
        items: normalizeBriefItems(updated.items, originalMessage),
        questions: updated.questions,
        checklist: updated.checklist,
      });
    } catch (err) {
      setSessionError({
        status: err?.status || null,
        message: err?.message || 'Could not regenerate updated brief.',
      });
    } finally {
      setIsSessionLoading(false);
    }
  };

  return (
    <div id="top" className="relative flex min-h-screen flex-col bg-paper text-ink">
      <PaperGrainOverlay />
      <Header
        hasBrief={hasBrief}
        isCopied={isCopied}
        onNewBrief={handleNewBrief}
        onCopyBrief={handleCopyBrief}
        onExportBrief={handleExportBrief}
      />

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 sm:py-8 lg:px-8">
        <div className={hasBrief ? 'space-y-6' : 'space-y-10'}>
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
              onChangeProjectTitle={setProjectTitle}
              originalMessage={originalMessage}
              items={brief.items}
              questions={brief.questions}
              checklist={brief.checklist}
              activeTab={activeTab}
              onTabChange={setActiveTab}
              activeItemId={activeItemId}
              hoveredItemId={hoveredItemId}
              onSelectItem={setActiveItemId}
              onHoverItem={setHoveredItemId}
              onUpdateBriefItem={handleUpdateBriefItem}
              onAddBriefItem={handleAddBriefItem}
              onDeleteBriefItem={handleDeleteBriefItem}
              onToggleChecklistItem={handleToggleChecklistItem}
              onUpdateChecklistItem={handleUpdateChecklistItem}
              onAddChecklistItem={handleAddChecklistItem}
              onDeleteChecklistItem={handleDeleteChecklistItem}
              sessionId={sessionId}
              clarificationResults={clarificationResults}
              isSessionLoading={isSessionLoading}
              sessionError={sessionError}
              onDismissSessionError={() => setSessionError(null)}
              onGenerateSession={handleGenerateSession}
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

      {copyToastVisible && (
        <div
          role="status"
          aria-live="polite"
          className="animate-stamp-in fixed right-5 bottom-5 z-40 flex items-center gap-2.5 rounded-md border border-ink/25 bg-surface px-3.5 py-2.5 text-xs font-medium text-ink shadow-[0_2px_10px_rgba(28,25,23,0.08)]"
        >
          <span className="inline-flex h-5 w-5 items-center justify-center rounded-full border border-confirmed-border bg-confirmed-bg text-confirmed">
            <Check className="h-3 w-3" strokeWidth={2.5} aria-hidden="true" />
          </span>
          <span>Brief copied to clipboard.</span>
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
            {USE_MOCK_DATA ? 'Mode: sample data (mockBrief.js)' : 'Mode: live API (/api/analyze)'}
          </span>
        </div>
      </footer>
    </div>
  );
}
