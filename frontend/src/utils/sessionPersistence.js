export const SESSION_STORAGE_KEY = 'briefready.activeSession.v1';

export function isSessionExpired(expiresAt) {
  if (!expiresAt || typeof expiresAt !== 'string') return false;
  const parsed = Date.parse(expiresAt);
  if (Number.isNaN(parsed)) return false;
  return Date.now() >= parsed;
}

export function savePersistedSession(state) {
  if (typeof window === 'undefined' || !window.sessionStorage) return false;
  try {
    // Never store backend secrets (e.g., GEMINI_API_KEY) in browser storage.
    const payload = {
      version: 1,
      sessionId: state.sessionId || null,
      sessionType: state.sessionType || 'guest',
      guestToken: state.guestToken || null,
      expiresAt: state.expiresAt || null,
      originalMessage: state.originalMessage || '',
      requestText: state.requestText || '',
      initialBrief: state.initialBrief || null,
      backendBrief: state.backendBrief || null,
      userEdits: state.userEdits || null,
      pendingAnswers: state.pendingAnswers || {},
      clarificationResults: state.clarificationResults || {},
      uiState: {
        activeTab: state.activeTab || 'items',
        itemsFilter: state.itemsFilter || 'all',
      },
      savedAt: new Date().toISOString(),
    };
    window.sessionStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(payload));
    return true;
  } catch {
    return false;
  }
}

export function loadPersistedSession() {
  if (typeof window === 'undefined' || !window.sessionStorage) return null;
  try {
    const raw = window.sessionStorage.getItem(SESSION_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object' || parsed.version !== 1) {
      return null;
    }
    if (!parsed.originalMessage && !parsed.backendBrief) {
      return null;
    }
    return {
      ...parsed,
      expired: isSessionExpired(parsed.expiresAt),
    };
  } catch {
    return null;
  }
}

export function clearPersistedSession() {
  if (typeof window === 'undefined' || !window.sessionStorage) return;
  try {
    window.sessionStorage.removeItem(SESSION_STORAGE_KEY);
  } catch {
    // Ignore storage errors in restricted browser contexts.
  }
}
