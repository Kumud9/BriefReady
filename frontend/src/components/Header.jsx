import React from 'react';
import { Download, FilePlus2, Loader2 } from 'lucide-react';
import { CopyMorphIcon } from './CopyMorphIcon.jsx';

export function Header({
  hasBrief,
  isCopied,
  isExporting = false,
  onNewBrief,
  onCopyBrief,
  onExportBrief,
}) {
  return (
    <header className="sticky top-0 z-30 border-b border-rule bg-paper/95 backdrop-blur-sm">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-2 px-4 sm:gap-4 sm:px-6 lg:px-8">
        <div className="flex shrink-0 items-baseline gap-3">
          <a
            href="#top"
            onClick={(event) => {
              event.preventDefault();
              window.scrollTo({ top: 0, behavior: 'smooth' });
            }}
            className="font-serif text-[25px] leading-none tracking-[-0.01em] whitespace-nowrap text-ink transition-opacity hover:opacity-80 sm:text-[28px]"
          >
            BriefReady
          </a>
          <span className="hidden h-3.5 w-px bg-rule-strong md:inline-block" aria-hidden="true" />
          <span className="hidden text-xs font-medium whitespace-nowrap text-muted md:inline">
            No Evidence, No Confirmation.
          </span>
        </div>

        <nav aria-label="Brief actions" className="flex shrink-0 items-center gap-1.5 sm:gap-2">
          <button
            type="button"
            onClick={onNewBrief}
            className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-md border border-rule bg-surface px-2.5 text-[13px] font-medium whitespace-nowrap text-ink transition-all duration-150 hover:border-rule-strong hover:bg-paper-subtle active:translate-y-[1px] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink sm:px-3"
          >
            <FilePlus2 className="h-3.5 w-3.5 shrink-0 text-muted" aria-hidden="true" />
            <span className="hidden sm:inline">New Brief</span>
            <span className="sm:hidden">New</span>
          </button>

          <button
            type="button"
            onClick={onCopyBrief}
            disabled={!hasBrief}
            aria-live="polite"
            className={`inline-flex h-9 shrink-0 items-center gap-1.5 rounded-md border px-2.5 text-[13px] font-medium whitespace-nowrap transition-all duration-150 active:translate-y-[1px] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink disabled:opacity-45 disabled:hover:border-rule disabled:hover:bg-surface disabled:active:translate-y-0 sm:px-3 ${
              isCopied
                ? 'border-confirmed-border bg-confirmed-bg text-confirmed'
                : 'border-rule bg-surface text-ink hover:border-rule-strong hover:bg-paper-subtle'
            }`}
            title={hasBrief ? 'Copy structured brief as Markdown' : 'Analyze a request first'}
          >
            <CopyMorphIcon copied={isCopied} className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">{isCopied ? 'Copied' : 'Copy Brief'}</span>
            <span className="sm:hidden">{isCopied ? 'Copied' : 'Copy'}</span>
          </button>

          <button
            type="button"
            onClick={onExportBrief}
            disabled={!hasBrief || isExporting}
            aria-busy={isExporting}
            className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-md bg-ink px-2.5 text-[13px] font-medium whitespace-nowrap text-white transition-all duration-150 hover:bg-[#2E2A27] active:translate-y-[1px] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink disabled:opacity-40 disabled:hover:bg-ink disabled:active:translate-y-0 sm:px-3.5"
            title={
              !hasBrief
                ? 'Analyze a request first'
                : isExporting
                  ? 'Generating PDF document…'
                  : 'Download formatted project brief as PDF'
            }
          >
            {isExporting ? (
              <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" aria-hidden="true" />
            ) : (
              <Download className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            )}
            <span className="hidden sm:inline">
              {isExporting ? 'Generating PDF…' : 'Download PDF'}
            </span>
            <span className="sm:hidden">{isExporting ? 'PDF…' : 'PDF'}</span>
          </button>
        </nav>
      </div>
    </header>
  );
}
