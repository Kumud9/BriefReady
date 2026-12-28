import React from 'react';
import { AlertTriangle, ShieldAlert } from 'lucide-react';

const STATUS_BADGE = {
  unconfirmed: {
    label: 'Unconfirmed assumption',
    pill: 'bg-unclear-bg text-unclear',
  },
  needs_clarification: {
    label: 'Needs clarification',
    pill: 'bg-missing-bg text-missing',
  },
  mitigated: {
    label: 'Mitigated',
    pill: 'bg-confirmed-bg text-confirmed',
  },
};

export function AssumptionsRisksTab({ assumptionsAndRisks = [] }) {
  return (
    <div className="animate-fade-in space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-rule pb-3">
        <div className="flex items-center gap-2">
          <ShieldAlert className="h-3.5 w-3.5 text-unclear" aria-hidden="true" />
          <h3 className="font-sans text-xs font-semibold tracking-[0.06em] text-ink uppercase">
            Assumptions & Risks
          </h3>
        </div>
        <span className="font-mono text-[11px] text-subtle">
          Assumptions are never promoted into confirmed requirements
        </span>
      </div>

      {assumptionsAndRisks.length === 0 ? (
        <p className="py-6 text-sm text-muted">
          No open assumptions or risks identified from the current brief.
        </p>
      ) : (
        <ul className="divide-y divide-rule">
          {assumptionsAndRisks.map((entry) => {
            const statusMeta =
              STATUS_BADGE[entry.confirmationStatus] || STATUS_BADGE.needs_clarification;

            return (
              <li key={entry.id} className="space-y-2.5 py-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="inline-flex items-center gap-1 rounded border border-rule bg-surface px-1.5 py-0.5 font-mono text-[10px] font-medium text-ink uppercase">
                      <AlertTriangle className="h-2.5 w-2.5 text-unclear" aria-hidden="true" />
                      {entry.kind === 'assumption' ? 'Assumption' : 'Risk'}
                    </span>
                    <span
                      className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium ${statusMeta.pill}`}
                    >
                      {statusMeta.label}
                    </span>
                    {entry.linkedItemName && (
                      <span className="text-[11px] text-subtle">
                        Related: {entry.linkedItemName}
                      </span>
                    )}
                  </div>
                </div>

                <p className="text-sm font-medium leading-snug text-ink">
                  {entry.description}
                </p>

                <dl className="grid grid-cols-1 gap-2 border-l-2 border-rule-strong pl-3 text-xs sm:grid-cols-3 sm:gap-4">
                  <div>
                    <dt className="text-[11px] font-semibold text-subtle uppercase">
                      Source / Reason
                    </dt>
                    <dd className="mt-0.5 text-muted">{entry.supportingSourceOrReason}</dd>
                  </div>
                  <div>
                    <dt className="text-[11px] font-semibold text-subtle uppercase">
                      Potential Impact
                    </dt>
                    <dd className="mt-0.5 text-muted">{entry.potentialImpact}</dd>
                  </div>
                  <div>
                    <dt className="text-[11px] font-semibold text-subtle uppercase">
                      Recommended Action
                    </dt>
                    <dd className="mt-0.5 text-ink">{entry.recommendedAction}</dd>
                  </div>
                </dl>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
