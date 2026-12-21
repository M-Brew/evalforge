const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL;

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public details?: unknown
  ) {
    super(message);
    this.name = "ApiError";
  }
}

// FastAPI validation errors (422) return `detail` as a list of
// { loc, msg } objects; other errors return a string.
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
    }
  );

  if (!response.ok) {
    let details: unknown;

    try {
      details = await response.json();
    } catch {
      details = await response.text();
    }

    const message =
      typeof details === "object" &&
      details !== null &&
      "detail" in details
        ? formatDetail(
            (details as { detail: unknown }).detail
          )
        : `Request failed with status ${response.status}`;

    throw new ApiError(
      message,
      response.status,
      details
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