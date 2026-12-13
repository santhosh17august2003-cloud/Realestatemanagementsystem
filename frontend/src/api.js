const isLocalDevelopment = ['localhost', '127.0.0.1'].includes(window.location.hostname);
const API_URL = process.env.REACT_APP_API_URL || (
  isLocalDevelopment ? 'http://localhost:8000/api' : `${window.location.origin}/api`
);
const ACCESS_KEY = 'haven_access';
const REFRESH_KEY = 'haven_refresh';

export function getAccessToken() {
  return sessionStorage.getItem(ACCESS_KEY);
}

export function setSession(tokens) {
  sessionStorage.setItem(ACCESS_KEY, tokens.access);
  if (tokens.refresh) sessionStorage.setItem(REFRESH_KEY, tokens.refresh);
}

export function clearSession() {
  sessionStorage.removeItem(ACCESS_KEY);
  sessionStorage.removeItem(REFRESH_KEY);
}

function resolveApiUrl(endpoint) {
  if (!/^https?:\/\//i.test(endpoint)) return `${API_URL}${endpoint}`;

  const url = new URL(endpoint);
  const apiOrigin = new URL(API_URL, window.location.origin).origin;
  if (url.origin !== apiOrigin) {
    throw new Error('Media URL does not match the configured API host.');
  }
  return url.href;
}

export function apiMediaUrl(value) {
  if (!value) return '';
  try {
    const media = new URL(value, API_URL);
    if (!media.pathname.startsWith('/api/property-media/')) return value;
    const apiOrigin = new URL(API_URL, window.location.origin).origin;
    return new URL(`${media.pathname}${media.search}${media.hash}`, apiOrigin).href;
  } catch {
    return value;
  }
}

async function parseResponse(response) {
  if (response.ok) {
    if (response.status === 204) return null;
    return response.json();
  }
  const data = await response.json().catch(() => ({}));
  const detail = data.detail || Object.entries(data)
    .map(([field, messages]) => `${field}: ${Array.isArray(messages) ? messages.join(', ') : messages}`)
    .join(' · ');
  throw new Error(detail || `Request failed (${response.status}).`);
}

async function fetchApiResponse(endpoint, options = {}) {
  const {
    method = 'GET',
    body,
    authenticated = true,
    headers = {},
  } = options;
  const requestHeaders = { ...headers };
  let requestBody = body;
  if (body && !(body instanceof FormData)) {
    requestHeaders['Content-Type'] = 'application/json';
    requestBody = JSON.stringify(body);
  }
  if (authenticated && getAccessToken()) {
    requestHeaders.Authorization = `Bearer ${getAccessToken()}`;
  }

  const url = resolveApiUrl(endpoint);
  const sendRequest = () => fetch(url, {
    method,
    headers: requestHeaders,
    body: requestBody,
  });
  let response = await sendRequest();
  if (response.status === 401 && authenticated) {
    const refresh = sessionStorage.getItem(REFRESH_KEY);
    if (refresh && url !== resolveApiUrl('/auth/token/refresh/')) {
      const refreshed = await fetch(`${API_URL}/auth/token/refresh/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh }),
      });
      if (refreshed.ok) {
        const tokens = await refreshed.json();
        setSession(tokens);
        requestHeaders.Authorization = `Bearer ${tokens.access}`;
        response = await sendRequest();
      } else {
        clearSession();
      }
    } else {
      clearSession();
    }
    if (response.status === 401) clearSession();
  }
  return response;
}

export async function api(endpoint, options = {}) {
  return parseResponse(await fetchApiResponse(endpoint, options));
}

export async function apiBlob(endpoint, options = {}) {
  const response = await fetchApiResponse(endpoint, options);
  if (!response.ok) return parseResponse(response);
  return response.blob();
}
