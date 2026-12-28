/**
 * Single source of sample data for BriefReady.
 *
 * Mirrors the exact JSON response shape returned by `POST /api/analyze`:
 * {
 *   items: Array<{
 *     id: string,
 *     category: string,
 *     label: string,
 *     value: string,              // Extracted value, or "To be confirmed" when unresolved
 *     summary: string,            // Brief explanation grounded in the request
 *     status: 'confirmed' | 'unclear' | 'missing',
 *     evidence: string | null,    // Exact substring quote from the original message
 *     ambiguityFlag?: string,     // Optional note explaining why wording is open to interpretation
 *     source?: 'ai' | 'user',     // Tracks AI-extracted vs user-edited fields
 *     userConfirmed?: boolean,    // True only when a human explicitly confirmed an edit
 *   }>,
 *   questions: Array<{
 *     id: string,
 *     priority: 'P1' | 'P2' | 'P3',
 *     topic: string,
 *     question: string,
 *     rationale: string,
 *   }>,
 *   checklist: Array<{
 *     id: string,
 *     kind: 'deliverable' | 'acceptance',
 *     text: string,
 *     category: string,
 *     statusLabel?: string,       // e.g. "To be confirmed" for unresolved acceptance criteria
 *     done: boolean,
 *   }>,
 * }
 *
 * Core trust rule: No Evidence, No Confirmation.
 * Every unresolved field must stay "To be confirmed" and AI suggestions
 * are never presented as confirmed.
 */

export const EXAMPLE_REQUEST = 'Build a modern website quickly.';

export const MAX_REQUEST_LENGTH = 5000;

export const REQUEST_TIMEOUT_MS = 70000;

export const MOCK_BRIEF = {
  items: [
    {
      id: 'item-1',
      category: 'Project Type',
      label: 'Primary Deliverable',
      value: 'Website',
      summary: 'The client explicitly requested a website. No other deliverables were stated.',
      status: 'confirmed',
      evidence: 'website',
      source: 'ai',
    },
    {
      id: 'item-2',
      category: 'Design Style',
      label: 'Visual Direction',
      value: 'To be confirmed',
      summary:
        'Wording is subjective and open to interpretation. No brand guidelines, layout cues, or reference sites were provided.',
      status: 'unclear',
      evidence: 'modern',
      ambiguityFlag: 'Subjective wording open to interpretation',
      source: 'ai',
    },
    {
      id: 'item-3',
      category: 'Timeline',
      label: 'Delivery Deadline',
      value: 'To be confirmed',
      summary:
        'Urgency is implied, but no launch date, turnaround window, or milestone schedule was stated.',
      status: 'unclear',
      evidence: 'quickly',
      ambiguityFlag: 'Unspecified timeframe — how quickly is "quickly"?',
      source: 'ai',
    },
    {
      id: 'item-4',
      category: 'Pages & Features',
      label: 'Required Pages & Functionality',
      value: 'To be confirmed',
      summary: 'Required pages, core features, forms, CMS needs, and integrations are not mentioned.',
      status: 'missing',
      evidence: null,
      source: 'ai',
    },
    {
      id: 'item-5',
      category: 'Content',
      label: 'Copy, Images & Brand Assets',
      value: 'To be confirmed',
      summary: 'Not stated who supplies website copy, photography, logo files, or approvals.',
      status: 'missing',
      evidence: null,
      source: 'ai',
    },
    {
      id: 'item-6',
      category: 'Responsibilities',
      label: 'Roles & Sign-Off Owners',
      value: 'To be confirmed',
      summary: 'Decision-makers, review turnaround expectations, and ownership boundaries are undefined.',
      status: 'missing',
      evidence: null,
      source: 'ai',
    },
    {
      id: 'item-7',
      category: 'Budget',
      label: 'Budget Range & Terms',
      value: 'To be confirmed',
      summary: 'No budget cap, pricing model, or payment milestones were included.',
      status: 'missing',
      evidence: null,
      source: 'ai',
    },
    {
      id: 'item-8',
      category: 'Definition of Done',
      label: 'Acceptance Criteria',
      value: 'To be confirmed',
      summary: 'No launch criteria, browser/device targets, or final acceptance conditions were specified.',
      status: 'missing',
      evidence: null,
      source: 'ai',
    },
  ],
  questions: [
    {
      id: 'q-1',
      priority: 'P1',
      topic: 'Timeline',
      question:
        'By what exact date do you need the website live, and is there an external deadline driving it?',
      rationale: 'Most blocking gap: resolves the ambiguous phrase "quickly" and sets feasibility.',
    },
    {
      id: 'q-2',
      priority: 'P1',
      topic: 'Pages & Features',
      question:
        'Which specific pages and core features must be included at launch (e.g., CMS, contact form, booking, payments)?',
      rationale: 'Defines engineering scope and prevents unplanned expansion.',
    },
    {
      id: 'q-3',
      priority: 'P1',
      topic: 'Budget',
      question: 'What is your target budget range or cap for this project?',
      rationale: 'Aligns scope, customization depth, and schedule before committing.',
    },
    {
      id: 'q-4',
      priority: 'P2',
      topic: 'Definition of Done',
      question: 'What conditions must be met for you to sign off and consider the website accepted?',
      rationale: 'Establishes clear acceptance criteria before development starts.',
    },
    {
      id: 'q-5',
      priority: 'P2',
      topic: 'Design Style',
      question:
        'Could you share two or three websites you consider "modern" and explain what you like about them?',
      rationale: 'Replaces subjective wording with concrete visual direction.',
    },
    {
      id: 'q-6',
      priority: 'P2',
      topic: 'Content',
      question:
        'Will you provide final text, images, and brand assets, or should content production be included?',
      rationale: 'Clarifies content ownership and avoids launch delays.',
    },
    {
      id: 'q-7',
      priority: 'P3',
      topic: 'Responsibilities',
      question: 'Who will review drafts and give final approval at each milestone?',
      rationale: 'Keeps feedback cycles predictable during a fast turnaround.',
    },
    {
      id: 'q-8',
      priority: 'P3',
      topic: 'Operations',
      question: 'Do you already have a domain, hosting platform, or post-launch maintenance owner?',
      rationale: 'Clarifies deployment setup, handoff, and long-term ownership.',
    },
  ],
  checklist: [
    {
      id: 'chk-1',
      kind: 'deliverable',
      text: 'Approved sitemap, page list, and launch-critical feature scope',
      category: 'Scope',
      done: false,
    },
    {
      id: 'chk-2',
      kind: 'deliverable',
      text: 'Responsive UI design layouts signed off using confirmed references',
      category: 'Design',
      done: false,
    },
    {
      id: 'chk-3',
      kind: 'deliverable',
      text: 'Final supplied copy, images, and brand assets placed across pages',
      category: 'Content',
      done: false,
    },
    {
      id: 'chk-4',
      kind: 'deliverable',
      text: 'Production website build deployed with domain, SSL, and hosting configured',
      category: 'Engineering',
      done: false,
    },
    {
      id: 'chk-5',
      kind: 'acceptance',
      text: 'Target launch date and milestone schedule confirmed in writing',
      category: 'Timeline',
      statusLabel: 'To be confirmed',
      done: false,
    },
    {
      id: 'chk-6',
      kind: 'acceptance',
      text: 'Desktop and mobile layout verification across agreed browsers',
      category: 'QA',
      statusLabel: 'To be confirmed',
      done: false,
    },
    {
      id: 'chk-7',
      kind: 'acceptance',
      text: 'Interactive flows (forms, links, navigation) verified end-to-end',
      category: 'QA',
      statusLabel: 'To be confirmed',
      done: false,
    },
    {
      id: 'chk-8',
      kind: 'acceptance',
      text: 'Final stakeholder sign-off and ownership handoff completed',
      category: 'Definition of Done',
      statusLabel: 'To be confirmed',
      done: false,
    },
  ],
};
