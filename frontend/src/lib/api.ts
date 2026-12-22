const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL;

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public details?: unknown,
    /** Machine-readable code, e.g. "EXPERIMENT_NOT_FOUND". */
    public code?: string
  ) {
    super(message);
    this.name = "ApiError";
  }
}

// Sent with every request. The API requires it for writes
// authenticated by the session cookie: a cross-site page cannot
// add it, so forged requests from other sites are refused.
export const CSRF_HEADER = "X-EvalForge-CSRF";

// Dispatched when the API rejects the session (expired or
// missing), so the auth provider can send the user to sign in.
export const UNAUTHORIZED_EVENT = "evalforge:unauthorized";

type ErrorEnvelope = {
  error: {
    code: string;
    message: string;
    details?: unknown;
  };
};

function isErrorEnvelope(value: unknown): value is ErrorEnvelope {
  return (
    typeof value === "object" &&
    value !== null &&
    "error" in value &&
    typeof (value as ErrorEnvelope).error === "object" &&
    (value as ErrorEnvelope).error !== null
  );
}

// Validation errors (422) carry a list of { loc, msg } objects
// in `details`; they are listed field by field.
function formatDetail(detail: unknown): string {
  if (!Array.isArray(detail)) {
    return String(detail);
  }

  return detail
    .map((item) => {
      if (typeof item !== "object" || item === null) {
        return String(item);
      }

      const { loc, msg } = item as {
        loc?: unknown[];
        msg?: string;
      };

      const field = Array.isArray(loc)
        ? loc.filter((part) => part !== "body").join(".")
        : "";

      return field ? `${field}: ${msg}` : String(msg);
    })
    .join("; ");
}

type RequestOptions = {
  method?: string;
  body?: unknown;
  headers?: HeadersInit;
};

async function request<T>(
  path: string,
  options: RequestOptions = {}
): Promise<T> {
  if (!API_BASE_URL) {
    throw new Error(
      "NEXT_PUBLIC_API_BASE_URL is not configured"
    );
  }

  const headers = new Headers(options.headers);

  headers.set(CSRF_HEADER, "1");

  const isFormData =
    options.body instanceof FormData;

  if (!isFormData && options.body !== undefined) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(
    `${API_BASE_URL}${path}`,
    {
      method: options.method ?? "GET",
      headers,
      body:
        options.body === undefined
          ? undefined
          : isFormData
            ? options.body as BodyInit | null
            : JSON.stringify(options.body),
      cache: "no-store",
      // Sends the HTTP-only session cookie to the API's origin.
      credentials: "include",
    }
  );

  if (!response.ok) {
    let details: unknown;

    try {
      details = await response.json();
    } catch {
      details = await response.text();
    }

    let message = `Request failed with status ${response.status}`;
    let code: string | undefined;

    if (isErrorEnvelope(details)) {
      code = details.error.code;
      message =
        code === "VALIDATION_ERROR" &&
        Array.isArray(details.error.details)
          ? formatDetail(details.error.details)
          : details.error.message;
    }

    if (
      response.status === 401 &&
      typeof window !== "undefined" &&
      !path.startsWith("/auth/")
    ) {
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }

    throw new ApiError(
      message,
      response.status,
      details,
      code
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return response.json() as Promise<T>;
}

export const api = {
  get<T>(path: string) {
    return request<T>(path);
  },

  post<T>(path: string, body?: unknown) {
    return request<T>(path, {
      method: "POST",
      body,
    });
  },

  patch<T>(path: string, body: unknown) {
    return request<T>(path, {
      method: "PATCH",
      body,
    });
  },

  delete<T>(path: string) {
    return request<T>(path, {
      method: "DELETE",
    });
  },

  upload<T>(path: string, formData: FormData) {
    return request<T>(path, {
      method: "POST",
      body: formData,
    });
  },
};