import { afterEach, describe, expect, it, vi } from "vitest";
import { buildAuthorizeUrl, consumeMicrosoftRedirect, startMicrosoftLogin } from "./microsoft.js";

const CONFIG = { enabled: true, tenant_id: "tenant-1", client_id: "client-1" };

function fakeLocation(hash = "") {
  return {
    origin: "https://example.github.io",
    pathname: "/reserve-flow/app/",
    search: "",
    hash,
    assign: vi.fn(),
  };
}

afterEach(() => sessionStorage.clear());

describe("microsoft", () => {
  it("будує адресу входу Microsoft для тенанта й застосунку", () => {
    const url = new URL(
      buildAuthorizeUrl({
        tenantId: "tenant-1",
        clientId: "client-1",
        nonce: "n",
        state: "s",
        redirect: "https://example.github.io/reserve-flow/app/",
      })
    );

    expect(url.origin + url.pathname).toBe(
      "https://login.microsoftonline.com/tenant-1/oauth2/v2.0/authorize"
    );
    expect(url.searchParams.get("client_id")).toBe("client-1");
    expect(url.searchParams.get("response_type")).toBe("id_token");
    expect(url.searchParams.get("nonce")).toBe("n");
    expect(url.searchParams.get("redirect_uri")).toBe("https://example.github.io/reserve-flow/app/");
  });

  it("перенаправляє на Microsoft і повертає токен з тим самим nonce", () => {
    const location = fakeLocation();
    startMicrosoftLogin(CONFIG, location);

    const sent = new URL(location.assign.mock.calls[0][0]);
    const nonce = sent.searchParams.get("nonce");
    const state = sent.searchParams.get("state");
    expect(nonce).toMatch(/^[0-9a-f]{32}$/);

    const history = { replaceState: vi.fn() };
    const result = consumeMicrosoftRedirect(
      fakeLocation(`#id_token=abc.def.ghi&state=${state}`),
      history
    );

    expect(result).toEqual({ idToken: "abc.def.ghi", nonce });
    expect(history.replaceState).toHaveBeenCalledWith(null, "", "/reserve-flow/app/");
  });

  it("відхиляє відповідь з чужим state", () => {
    startMicrosoftLogin(CONFIG, fakeLocation());

    const result = consumeMicrosoftRedirect(fakeLocation("#id_token=x&state=forged"), {
      replaceState: vi.fn(),
    });

    expect(result).toEqual({ error: "state" });
  });

  it("передає помилку від Microsoft і нічого не робить без відповіді", () => {
    const history = { replaceState: vi.fn() };

    expect(consumeMicrosoftRedirect(fakeLocation("#error=access_denied"), history)).toEqual({
      error: "access_denied",
    });
    expect(consumeMicrosoftRedirect(fakeLocation(""), history)).toBeNull();
  });
});
