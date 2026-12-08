// Вхід через Microsoft Entra ID НаУКМА (FR-001): OpenID Connect з перенаправленням.
// Браузер іде на сторінку входу Microsoft і повертається сюди з id_token у фрагменті URL
// (#id_token=...). Сам токен перевіряє бекенд (POST /auth/microsoft): підпис, тенант,
// застосунок, строк дії і nonce. Тут лише nonce і state, щоб чужий токен не підставили.

const STORAGE_KEY = "reserve-flow-microsoft";
const AUTHORITY = "https://login.microsoftonline.com";

function randomString() {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

/** Адреса сторінки застосунку без query і фрагмента — redirect URI в Entra ID. */
export function redirectUri(location = window.location) {
  return `${location.origin}${location.pathname}`;
}

export function buildAuthorizeUrl({ tenantId, clientId, nonce, state, redirect }) {
  const url = new URL(`${AUTHORITY}/${tenantId}/oauth2/v2.0/authorize`);
  url.search = new URLSearchParams({
    client_id: clientId,
    response_type: "id_token",
    response_mode: "fragment",
    redirect_uri: redirect,
    scope: "openid profile email",
    nonce,
    state,
    prompt: "select_account",
    domain_hint: "ukma.edu.ua",
  }).toString();
  return url.toString();
}

/** Запам'ятовує nonce і state та перенаправляє на вхід Microsoft. */
export function startMicrosoftLogin(config, location = window.location) {
  const nonce = randomString();
  const state = randomString();
  sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ nonce, state }));
  location.assign(
    buildAuthorizeUrl({
      tenantId: config.tenant_id,
      clientId: config.client_id,
      nonce,
      state,
      redirect: redirectUri(location),
    })
  );
}

/**
 * Читає відповідь Microsoft з фрагмента URL і прибирає її з адресного рядка.
 * Повертає null (відповіді немає), { idToken, nonce } або { error }.
 */
export function consumeMicrosoftRedirect(location = window.location, history = window.history) {
  const params = new URLSearchParams(location.hash.replace(/^#/, ""));
  if (!params.has("id_token") && !params.has("error")) return null;

  history.replaceState(null, "", `${location.pathname}${location.search}`);
  let saved = null;
  try {
    saved = JSON.parse(sessionStorage.getItem(STORAGE_KEY));
    sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    saved = null;
  }

  if (params.has("error")) return { error: params.get("error_description") || params.get("error") };
  if (!saved || params.get("state") !== saved.state) return { error: "state" };
  return { idToken: params.get("id_token"), nonce: saved.nonce };
}

// Використання ШІ: код написано за допомогою ШІ Claude.
