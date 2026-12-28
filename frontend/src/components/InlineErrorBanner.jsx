import React from 'react';
import { AlertCircle, RotateCcw, X } from 'lucide-react';

const CODE_CONTEXT = {
  AI_CONFIG_ERROR: 'Missing API configuration',
  AI_TIMEOUT: 'Gemini request timed out',
  TIMEOUT: 'Request timed out',
  AI_RATE_LIMITED: 'Rate limit exceeded',
  RATE_LIMIT_EXCEEDED: 'Rate limit exceeded',
  SESSION_EXPIRED: 'Session expired',
  SESSION_FORBIDDEN: 'Session access denied',
  SESSION_NOT_FOUND: 'Session not found',
  NOT_FOUND: 'Not found',
  VALIDATION_ERROR: 'Invalid request',
  BAD_REQUEST: 'Invalid request',
  AI_ERROR: 'Backend AI failure',
  UPSTREAM_UNAVAILABLE: 'Backend unreachable',
};

const STATUS_CONTEXT = {
  400: 'Invalid request',
  403: 'Session forbidden',
  404: 'Not found',
  410: 'Session expired',
  422: 'Validation error',
  429: 'Rate limit exceeded',
  500: 'Server error',
  502: 'Upstream gateway error',
  503: 'Service unavailable',
  504: 'Request timed out',
};

export function InlineErrorBanner({
  error,
  onRetry,
  retryLabel = 'Try again',
  onDismiss,
}) {
  if (!error) return null;

  const statusLabel = error.status ? `HTTP ${error.status}` : 'Request failed';
  const contextLabel =
    (error.code && CODE_CONTEXT[error.code]) ||
    (error.status ? STATUS_CONTEXT[error.status] || 'Error' : 'Error');

  return (
    <div
      role="alert"
      aria-live="assertive"
      className="animate-fade-in rounded-md border border-missing-border border-l-[3px] border-l-missing bg-surface px-4 py-3.5"
    >
      <div className="flex items-start gap-3">
        <AlertCircle
          className="mt-0.5 h-4 w-4 shrink-0 text-missing"
          aria-hidden="true"
        />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center rounded bg-missing-bg px-1.5 py-0.5 font-mono text-[11px] font-medium text-missing">
              {statusLabel}
            </span>
            <span className="text-xs font-medium text-missing">
              {contextLabel}
            </span>
          </div>
          <p className="mt-1.5 text-sm leading-relaxed text-ink">
            {error.message}
          </p>
          {onRetry && (
            <button
              type="button"
              onClick={onRetry}
              className="mt-2.5 inline-flex items-center gap-1.5 text-xs font-medium text-ink underline decoration-rule-strong underline-offset-4 transition-colors hover:decoration-ink"
            >
              <RotateCcw className="h-3 w-3" aria-hidden="true" />
              {retryLabel}
            </button>
          )}
        </div>
        {onDismiss && (
          <button
            type="button"
            onClick={onDismiss}
            aria-label="Dismiss error"
            className="rounded p-1 text-muted transition-colors hover:bg-paper-subtle hover:text-ink"
          >
            <X className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        )}
      </div>
    </div>
  );
}
