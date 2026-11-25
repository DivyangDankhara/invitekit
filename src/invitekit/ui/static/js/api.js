// Talking to the local InviteKit server. Every call carries the page's token.

const TOKEN = document.querySelector('meta[name="invitekit-token"]').content;

export class ApiError extends Error {
  constructor(status, errors) {
    super(errors.join("\n"));
    this.status = status;
    this.errors = errors;
  }
}

async function call(method, url, body, isForm = false) {
  const opts = { method, headers: { "X-Invitekit-Token": TOKEN } };
  if (body !== undefined) {
    if (isForm) {
      opts.body = body;
    } else {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
  }
  let response;
  try {
    response = await fetch(url, opts);
  } catch {
    throw new ApiError(0, ["InviteKit has stopped running. Start it again, then reload this page."]);
  }
  let data = null;
  try {
    data = await response.json();
  } catch {
    /* not JSON */
  }
  if (!response.ok) {
    throw new ApiError(response.status, (data && data.errors) || [`The editor answered with error ${response.status}.`]);
  }
  return data;
}

export const api = {
  get: (url) => call("GET", url),
  post: (url, body) => call("POST", url, body ?? {}),
  put: (url, body) => call("PUT", url, body),
  form: (url, formData) => call("POST", url, formData, true),
};

export function withToken(url) {
  return `${url}${url.includes("?") ? "&" : "?"}token=${encodeURIComponent(TOKEN)}`;
}
