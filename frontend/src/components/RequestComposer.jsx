import React, { useEffect, useState } from 'react';
import { ArrowRight, ChevronDown, Loader2, Pencil } from 'lucide-react';
import { MAX_REQUEST_LENGTH, REQUEST_TIMEOUT_MS } from '../data/mockBrief.js';
import { InlineErrorBanner } from './InlineErrorBanner.jsx';
import {
  CharacterMeterRing,
  EmptyComposerSpotArt,
  ScanningDocumentLoader,
} from './EditorialVisuals.jsx';

export function RequestComposer({
  value,
  onChange,
  onTryExample,
  onAnalyze,
  onCancel,
  isLoading,
  elapsedSeconds,
  error,
  onDismissError,
  textareaRef,
  compact = false,
}) {
  const [isExpanded, setIsExpanded] = useState(!compact);

  useEffect(() => {
    setIsExpanded(!compact);
  }, [compact]);

  // Re-open automatically when an error occurs or while actively analyzing.
  useEffect(() => {
    if (error || isLoading) {
      setIsExpanded(true);
    }
  }, [error, isLoading]);

  const charCount = value.length;
  const isEmpty = value.trim().length === 0;
  const isNearLimit = charCount >= MAX_REQUEST_LENGTH * 0.9;
  const maxSeconds = Math.round(REQUEST_TIMEOUT_MS / 1000);

  const handleSubmit = (event) => {
    event.preventDefault();
    if (isEmpty || isLoading) return;
    onAnalyze();
  };

  const handleKeyDown = (event) => {
    if ((event.metaKey || event.ctrlKey) && event.key === 'Enter') {
      event.preventDefault();
      if (!isEmpty && !isLoading) {
        onAnalyze();
      }
    }
  };

  // Collapsed editorial bar shown right after analysis so the brief sits above the fold.
  if (compact && !isExpanded && !isLoading && !error) {
    return (
      <section
        aria-label="Client request summary"
        className="animate-fade-in border-b border-rule pb-3"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex min-w-0 flex-1 items-baseline gap-3">
            <span className="shrink-0 text-[11px] font-medium tracking-[0.06em] text-subtle uppercase">
              Source
            </span>
            <p className="truncate text-sm text-muted">“{value.trim()}”</p>
            <span className="hidden shrink-0 font-mono text-[11px] text-subtle tabular-nums sm:inline">
              {charCount} / {MAX_REQUEST_LENGTH}
            </span>
          </div>

          <button
            type="button"
            onClick={() => {
              setIsExpanded(true);
              window.setTimeout(() => textareaRef.current?.focus(), 40);
            }}
            className="inline-flex h-7 shrink-0 items-center gap-1.5 text-xs font-medium text-ink underline decoration-rule-strong underline-offset-4 transition-colors hover:decoration-ink"
          >
            <Pencil className="h-3 w-3 text-muted" aria-hidden="true" />
            <span>Edit request</span>
          </button>
        </div>
      </section>
    );
  }

  return (
    <section
      aria-labelledby="composer-heading"
      className={
        compact
          ? 'animate-fade-in border-b border-rule pb-5'
          : 'border-b border-rule pb-8'
      }
    >
      <form onSubmit={handleSubmit} noValidate>
        <div className="flex flex-wrap items-center justify-between gap-3">
          {compact ? (
            <h2
              id="composer-heading"
              className="font-sans text-xs font-semibold tracking-[0.06em] text-muted uppercase"
            >
              Client Request
            </h2>
          ) : (
            <h1
              id="composer-heading"
              className="font-serif text-[38px] leading-[1.08] tracking-[-0.015em] text-ink sm:text-[46px]"
            >
              From vague request to clear brief.
            </h1>
          )}

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onTryExample}
              disabled={isLoading}
              className="inline-flex h-8 items-center rounded-md border border-rule bg-surface px-3 text-xs font-medium text-ink transition-all duration-150 hover:border-rule-strong hover:bg-paper-subtle active:translate-y-[1px] disabled:opacity-50"
            >
              Try Example
            </button>

            {compact && !isLoading && (
              <button
                type="button"
                onClick={() => setIsExpanded(false)}
                className="inline-flex h-8 items-center gap-1 px-2 text-xs font-medium text-muted transition-colors hover:text-ink active:translate-y-[1px]"
              >
                <ChevronDown className="h-3.5 w-3.5 rotate-180" aria-hidden="true" />
                <span>Collapse</span>
              </button>
            )}
          </div>
        </div>

        <div className={compact ? 'relative mt-3' : 'relative mt-6'}>
          <label htmlFor="client-request-input" className="sr-only">
            Client request message
          </label>
          <textarea
            ref={textareaRef}
            id="client-request-input"
            value={value}
            onChange={(event) =>
              onChange(event.target.value.slice(0, MAX_REQUEST_LENGTH))
            }
            onKeyDown={handleKeyDown}
            disabled={isLoading}
            rows={compact ? 3 : 5}
            maxLength={MAX_REQUEST_LENGTH}
            placeholder="Paste the client's message here…"
            className="w-full resize-y rounded-md border border-[#DFDAD0] bg-surface px-4 py-3.5 text-[15px] leading-relaxed text-ink placeholder:text-subtle transition-[border-color,box-shadow] duration-200 focus:border-[#1F3A32] focus:shadow-[0_0_0_3px_rgba(31,58,50,0.08)] focus:outline-none disabled:opacity-65"
          />
          <EmptyComposerSpotArt visible={value.length === 0 && !isLoading} />
        </div>

        <div className="mt-3.5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <CharacterMeterRing count={charCount} max={MAX_REQUEST_LENGTH} />
            <span
              className={`font-mono text-xs tabular-nums transition-colors duration-200 ${
                charCount >= MAX_REQUEST_LENGTH * 0.96
                  ? 'font-medium text-missing'
                  : isNearLimit
                    ? 'font-medium text-unclear'
                    : 'text-subtle'
              }`}
              aria-live="polite"
            >
              {charCount} / {MAX_REQUEST_LENGTH}
            </span>
          </div>

          <div className="flex items-center gap-2.5">
            {isLoading && (
              <button
                type="button"
                onClick={onCancel}
                className="inline-flex h-9 items-center rounded-md px-3 text-[13px] font-medium text-muted transition-all duration-150 hover:text-ink active:translate-y-[1px]"
              >
                Cancel
              </button>
            )}

            <button
              type="submit"
              disabled={isEmpty || isLoading}
              className="group inline-flex h-10 min-w-[152px] items-center justify-center gap-2 rounded-md bg-ink px-4 text-[13px] font-medium text-white transition-all duration-150 hover:bg-[#2E2A27] active:translate-y-[1px] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink disabled:bg-ink/35 disabled:hover:bg-ink/35 disabled:active:translate-y-0"
            >
              {isLoading ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  <span>Analyzing…</span>
                </>
              ) : (
                <>
                  <span>Analyze Request</span>
                  <ArrowRight
                    className="h-3.5 w-3.5 transition-transform duration-150 group-hover:translate-x-0.5"
                    aria-hidden="true"
                  />
                </>
              )}
            </button>
          </div>
        </div>

        {isLoading && (
          <div className="animate-fade-in mt-5 flex items-center gap-4 border-t border-rule pt-4">
            <ScanningDocumentLoader />
            <div className="min-w-0 flex-1 space-y-2">
              <div className="flex items-center justify-between gap-2 text-xs text-muted">
                <span className="font-medium text-ink">
                  {elapsedSeconds >= 10
                    ? 'Waiting for AI extraction (up to 60s on backend)…'
                    : 'Scanning for stated requirements, ambiguity & gaps…'}
                </span>
                <span className="font-mono tabular-nums text-subtle">
                  {elapsedSeconds}s / {maxSeconds}s
                </span>
              </div>
              <div className="h-[2px] w-full overflow-hidden rounded-full bg-rule">
                <div className="animate-progress-bar h-full w-1/3 rounded-full bg-ink" />
              </div>
            </div>
          </div>
        )}

        {error && !isLoading && (
          <div className="mt-4">
            <InlineErrorBanner
              error={error}
              onRetry={isEmpty ? null : onAnalyze}
              onDismiss={onDismissError}
            />
          </div>
        )}
      </form>
    </section>
  );
}
