import {
  EXAMPLE_REQUEST,
  MOCK_BRIEF,
  REQUEST_TIMEOUT_MS,
} from '../data/mockBrief.js';

/**
 * Integration switch for the FastAPI backend.
 *
 * Set `VITE_USE_MOCK_API=true` in `.env.local` (or `.env`) to fall back to
 * offline sample data (`mockBrief.js`). Defaults to `false` (live FastAPI backend).
 */
export const USE_MOCK_DATA = import.meta.env.VITE_USE_MOCK_API === 'true';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL
  ? import.meta.env.VITE_API_BASE_URL.replace(/\/$/, '')
  : '';

export const ANALYZE_ENDPOINT = `${API_BASE_URL}/api/analyze`;
export const GENERATE_BRIEF_ENDPOINT = `${API_BASE_URL}/api/generate-brief`;
export const CLARIFICATION_ANSWER_ENDPOINT = `${API_BASE_URL}/api/clarifications/answer`;
export const UPDATED_BRIEF_ENDPOINT = `${API_BASE_URL}/api/generate-brief/updated`;

const REQUEST_TIMEOUT_SECONDS = Math.round(REQUEST_TIMEOUT_MS / 1000);

const ERROR_FALLBACK_MESSAGES = {
  400: 'The request could not be processed. Please review the text and try again.',
  403: 'This clarification session cannot be accessed with the current token.',
  404: 'The requested clarification session or question was not found.',
  410: 'This guest clarification session has expired. Generate a new brief session to continue.',
  422: 'The client request could not be processed. Please review the text and try again.',
  429: 'Too many requests were sent in a short time. Please wait a moment and try again.',
  500: 'The backend encountered an unexpected error. Please try again in a moment.',
  502: 'The analysis service returned an invalid response. Please try again in a moment.',
  503: 'Unable to reach the BriefReady backend. Check that the API server is running and try again.',
  504: `The request timed out after ${REQUEST_TIMEOUT_SECONDS} seconds while waiting for the AI service. Please retry.`,
};

export class BriefApiError extends Error {
  constructor(message, status = null, code = null) {
    super(message);
    this.name = 'BriefApiError';
    this.status = status;
    this.code = code;
  }
}

function cloneMockBrief() {
  return {
    items: MOCK_BRIEF.items.map((item) => ({ ...item })),
    questions: MOCK_BRIEF.questions.map((question) => ({ ...question })),
    checklist: MOCK_BRIEF.checklist.map((entry) => ({ ...entry })),
  };
}

function extractErrorMessage(payload, status) {
  if (payload && typeof payload === 'object') {
    if (typeof payload?.error?.message === 'string' && payload.error.message.trim()) {
      return payload.error.message.trim();
    }
    if (typeof payload?.detail === 'string' && payload.detail.trim()) {
      return payload.detail.trim();
    }
    if (typeof payload?.message === 'string' && payload.message.trim()) {
      return payload.message.trim();
    }
  }
  return (
    ERROR_FALLBACK_MESSAGES[status] ||
    'Something went wrong while analyzing the request. Please try again.'
  );
}

function delay(ms, signal) {
  return new Promise((resolve, reject) => {
    const timer = window.setTimeout(() => {
      cleanup();
      resolve();
    }, ms);

    const onAbort = () => {
      window.clearTimeout(timer);
      cleanup();
      reject(new DOMException('Request aborted', 'AbortError'));
    };

    const cleanup = () => {
      if (signal) signal.removeEventListener('abort', onAbort);
    };

    if (signal) {
      if (signal.aborted) {
        onAbort();
        return;
      }
      signal.addEventListener('abort', onAbort);
    }
  });
}

function humanizeFieldName(field) {
  if (!field || typeof field !== 'string') return 'Requirement';
  return field
    .replace(/[_-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

const STATUS_CATEGORY_DEFAULT = {
  confirmed: 'Confirmed Requirement',
  unclear: 'Needs Clarification',
  missing: 'Missing Information',
};

const BRIEF_PRIORITY_MAP = {
  high: 'P1',
  medium: 'P2',
  low: 'P3',
};

function mapAnalyzeItem(rawItem, index) {
  const status =
    rawItem?.status === 'confirmed' ||
    rawItem?.status === 'unclear' ||
    rawItem?.status === 'missing'
      ? rawItem.status
      : 'unclear';

  const label =
    (typeof rawItem?.label === 'string' && rawItem.label.trim()) ||
    humanizeFieldName(rawItem?.field);
  const category =
    (typeof rawItem?.category === 'string' && rawItem.category.trim()) ||
    STATUS_CATEGORY_DEFAULT[status];
  const rawValue = typeof rawItem?.value === 'string' ? rawItem.value.trim() : '';

  const summary =
    (typeof rawItem?.summary === 'string' && rawItem.summary.trim()) ||
    (status === 'unclear' && rawValue && rawValue !== 'To be confirmed'
      ? rawValue
      : status === 'missing'
        ? 'Not specified in the original client request.'
        : '');

  return {
    id:
      (typeof rawItem?.id === 'string' && rawItem.id.trim()) ||
      `item-${index + 1}`,
    category,
    label,
    value: status === 'confirmed' ? rawValue || 'Confirmed' : 'To be confirmed',
    summary,
    status,
    evidence:
      typeof rawItem?.evidence === 'string' && rawItem.evidence.trim()
        ? rawItem.evidence
        : null,
    ambiguityFlag:
      rawItem?.ambiguityFlag ||
      (status === 'unclear' ? 'Needs clarification' : undefined),
    source: rawItem?.source || 'ai',
  };
}

function mapAnalyzeQuestion(rawQuestion, index) {
  let priority = 'P2';
  if (typeof rawQuestion?.priority === 'number') {
    const clamped = Math.min(3, Math.max(1, Math.round(rawQuestion.priority)));
    priority = `P${clamped}`;
  } else if (typeof rawQuestion?.priority === 'string') {
    const normalized = rawQuestion.priority.trim().toLowerCase();
    if (BRIEF_PRIORITY_MAP[normalized]) {
      priority = BRIEF_PRIORITY_MAP[normalized];
    } else if (['p1', 'p2', 'p3'].includes(normalized)) {
      priority = normalized.toUpperCase();
    }
  }

  return {
    id:
      (typeof rawQuestion?.id === 'string' && rawQuestion.id.trim()) ||
      `q-${index + 1}`,
    priority,
    topic: typeof rawQuestion?.topic === 'string' ? rawQuestion.topic.trim() : '',
    question:
      (typeof rawQuestion?.question === 'string' && rawQuestion.question.trim()) ||
      (typeof rawQuestion?.text === 'string' ? rawQuestion.text.trim() : ''),
    rationale:
      typeof rawQuestion?.rationale === 'string' ? rawQuestion.rationale.trim() : '',
  };
}

function mapAnalyzeChecklistEntry(rawEntry, index) {
  if (typeof rawEntry === 'string') {
    return {
      id: `chk-${index + 1}`,
      kind: 'deliverable',
      text: rawEntry,
      category: 'Deliverable',
      done: false,
    };
  }

  return {
    id:
      (typeof rawEntry?.id === 'string' && rawEntry.id.trim()) ||
      `chk-${index + 1}`,
    kind: rawEntry?.kind === 'acceptance' ? 'acceptance' : 'deliverable',
    text:
      (typeof rawEntry?.text === 'string' && rawEntry.text.trim()) ||
      (typeof rawEntry?.title === 'string' ? rawEntry.title.trim() : ''),
    category:
      (typeof rawEntry?.category === 'string' && rawEntry.category.trim()) ||
      'Deliverable',
    statusLabel: rawEntry?.statusLabel,
    done: Boolean(rawEntry?.done ?? rawEntry?.completed),
  };
}

function mapAnalyzeResponse(payload) {
  const rawItems = Array.isArray(payload?.items) ? payload.items : [];
  const rawQuestions = Array.isArray(payload?.questions) ? payload.questions : [];
  const rawChecklist = Array.isArray(payload?.checklist) ? payload.checklist : [];

  return {
    items: rawItems.map(mapAnalyzeItem),
    questions: rawQuestions
      .map(mapAnalyzeQuestion)
      .filter((question) => Boolean(question.question)),
    checklist: rawChecklist
      .map(mapAnalyzeChecklistEntry)
      .filter((entry) => Boolean(entry.text)),
  };
}

function mapUnifiedBriefResponse(payload, headerGuestToken = null) {
  const items = [];

  for (const req of payload?.confirmed_requirements || []) {
    const firstQuote = req?.evidence?.[0]?.quote || null;
    const hasClarification = Array.isArray(req?.clarification_evidence) && req.clarification_evidence.length > 0;
    items.push({
      id: req.id,
      category: humanizeFieldName(req.category || 'requirement'),
      label: req.name,
      value: req.name,
      summary: req.description || '',
      status: 'confirmed',
      evidence: firstQuote,
      source: hasClarification ? 'user' : 'ai',
      userConfirmed: hasClarification,
    });
  }

  for (const req of payload?.unclear_requirements || []) {
    const firstQuote = req?.original_evidence?.[0]?.quote || null;
    items.push({
      id: req.id,
      category: req.source_requirement ? `Needs Clarification · ${req.source_requirement}` : 'Needs Clarification',
      label: req.name,
      value: 'To be confirmed',
      summary: req.why_clarification_is_needed || req.what_remains_unclear || '',
      status: 'unclear',
      evidence: firstQuote,
      ambiguityFlag: req.what_remains_unclear || 'Needs clarification',
      source: 'ai',
    });
  }

  for (const missing of payload?.missing_information || []) {
    items.push({
      id: missing.id,
      category: humanizeFieldName(missing.category || 'missing_information'),
      label: missing.field_name,
      value: 'To be confirmed',
      summary: missing.description || 'Not specified in the original client request.',
      status: 'missing',
      evidence: missing?.evidence?.[0]?.quote || null,
      source: 'ai',
    });
  }

  const questions = (payload?.clarification_questions || [])
    .map((q, index) => ({
      id: q.id || `q-${index + 1}`,
      priority: BRIEF_PRIORITY_MAP[q.priority] || 'P2',
      topic: humanizeFieldName(q.topic || ''),
      question: q.question,
      rationale: q.linked_item_name ? `Clarifies: ${q.linked_item_name}` : '',
    }))
    .filter((q) => Boolean(q.question));

  const checklist = (payload?.deliverables_checklist || [])
    .map((entry, index) => ({
      id: entry.id || `chk-${index + 1}`,
      kind: 'deliverable',
      text: entry.title || entry.requirement_name || '',
      category: humanizeFieldName(entry.category || 'deliverable'),
      done: Boolean(entry.completed || entry.status === 'completed'),
    }))
    .filter((entry) => Boolean(entry.text));

  return {
    sessionId: payload?.session_id || null,
    guestToken: headerGuestToken || payload?.guest_token || null,
    expiresAt: payload?.expires_at || null,
    projectTitle: payload?.project_overview?.title || '',
    projectSummary: payload?.project_overview?.summary || '',
    items,
    questions,
    checklist,
    resolvedClarifications: Array.isArray(payload?.resolved_clarifications)
      ? payload.resolved_clarifications
      : [],
  };
}

async function apiPostJson(endpoint, body, { headers = {}, signal: externalSignal } = {}) {
  const controller = new AbortController();
  let timedOut = false;

  const timeoutId = window.setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, REQUEST_TIMEOUT_MS);

  const forwardAbort = () => controller.abort();
  if (externalSignal) {
    if (externalSignal.aborted) {
      window.clearTimeout(timeoutId);
      throw new DOMException('Request cancelled', 'AbortError');
    }
    externalSignal.addEventListener('abort', forwardAbort);
  }

  try {
    const response = await fetch(endpoint, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
        ...headers,
      },
      body: JSON.stringify(body),
      signal: controller.signal,
    });

    let payload = null;
    const contentType = response.headers.get('content-type') || '';
    if (contentType.includes('application/json')) {
      payload = await response.json().catch(() => null);
    }

    if (!response.ok) {
      const status = response.status;
      throw new BriefApiError(
        extractErrorMessage(payload, status),
        status,
        payload?.error?.code || null
      );
    }

    return { payload, response };
  } catch (error) {
    if (error instanceof BriefApiError) {
      throw error;
    }

    if (error?.name === 'AbortError') {
      if (timedOut) {
        throw new BriefApiError(ERROR_FALLBACK_MESSAGES[504], 504, 'TIMEOUT');
      }
      throw error;
    }

    throw new BriefApiError(
      ERROR_FALLBACK_MESSAGES[503],
      503,
      'UPSTREAM_UNAVAILABLE'
    );
  } finally {
    window.clearTimeout(timeoutId);
    if (externalSignal) {
      externalSignal.removeEventListener('abort', forwardAbort);
    }
  }
}

/**
 * Analyze a raw client request via `POST /api/analyze`.
 */
export async function analyzeBriefRequest(rawText, { signal: externalSignal } = {}) {
  const text = rawText.trim();

  if (!text) {
    throw new BriefApiError(ERROR_FALLBACK_MESSAGES[422], 422, 'VALIDATION_ERROR');
  }

  if (USE_MOCK_DATA) {
    await delay(1100, externalSignal);
    void EXAMPLE_REQUEST;
    return cloneMockBrief();
  }

  const { payload } = await apiPostJson(
    ANALYZE_ENDPOINT,
    { message: text },
    { signal: externalSignal }
  );
  return mapAnalyzeResponse(payload);
}

/**
 * Generate a persisted guest ProjectBrief session via `POST /api/generate-brief`.
 */
export async function generateFinalBrief(rawText, { signal: externalSignal } = {}) {
  const text = rawText.trim();
  if (text.length < 5) {
    throw new BriefApiError(
      'Enter at least 5 characters to generate a clarification session.',
      422,
      'VALIDATION_ERROR'
    );
  }

  if (USE_MOCK_DATA) {
    await delay(600, externalSignal);
    return {
      sessionId: 'mock-session-1',
      guestToken: 'mock-guest-token',
      expiresAt: null,
      projectTitle: 'Website Project Brief',
      projectSummary: 'Sample brief generated in offline mock mode.',
      ...cloneMockBrief(),
      resolvedClarifications: [],
    };
  }

  const { payload, response } = await apiPostJson(
    GENERATE_BRIEF_ENDPOINT,
    { project_request: text },
    { signal: externalSignal }
  );
  return mapUnifiedBriefResponse(payload, response.headers.get('X-Guest-Token'));
}

/**
 * Submit a clarification answer for an active session via `POST /api/clarifications/answer`.
 */
export async function submitClarificationAnswer(
  { sessionId, questionId, answer, guestToken },
  { signal: externalSignal } = {}
) {
  const trimmedAnswer = (answer || '').trim();
  if (!sessionId || !questionId || !trimmedAnswer) {
    throw new BriefApiError('Enter a clarification answer before submitting.', 422, 'VALIDATION_ERROR');
  }

  if (USE_MOCK_DATA) {
    await delay(350, externalSignal);
    return {
      session_id: sessionId,
      question_id: questionId,
      answer: trimmedAnswer,
      status: 'answered',
      resolved: true,
      follow_up_question: null,
      reason: 'Recorded locally in sample mode.',
    };
  }

  const headers = guestToken ? { 'X-Guest-Token': guestToken } : {};
  const { payload } = await apiPostJson(
    CLARIFICATION_ANSWER_ENDPOINT,
    {
      session_id: sessionId,
      question_id: questionId,
      answer: trimmedAnswer,
      ...(guestToken ? { guest_token: guestToken } : {}),
    },
    { headers, signal: externalSignal }
  );
  return payload;
}

/**
 * Regenerate the updated ProjectBrief via `POST /api/generate-brief/updated`.
 */
export async function regenerateUpdatedBrief(
  { sessionId, guestToken },
  { signal: externalSignal } = {}
) {
  if (!sessionId) {
    throw new BriefApiError('Start a brief session before regenerating.', 400, 'BAD_REQUEST');
  }

  if (USE_MOCK_DATA) {
    await delay(400, externalSignal);
    return {
      sessionId,
      guestToken,
      expiresAt: null,
      projectTitle: 'Updated Website Project Brief',
      projectSummary: 'Updated sample brief in offline mock mode.',
      ...cloneMockBrief(),
      resolvedClarifications: [],
    };
  }

  const headers = guestToken ? { 'X-Guest-Token': guestToken } : {};
  const { payload } = await apiPostJson(
    UPDATED_BRIEF_ENDPOINT,
    {
      session_id: sessionId,
      ...(guestToken ? { guest_token: guestToken } : {}),
    },
    { headers, signal: externalSignal }
  );
  return mapUnifiedBriefResponse(payload, guestToken);
}
