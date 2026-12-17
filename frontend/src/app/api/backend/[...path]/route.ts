import { NextRequest, NextResponse } from "next/server";
import { getServerSession } from "next-auth";
import { authOptions } from "@/lib/auth";

const BACKEND_BASE =
  process.env.BACKEND_INTERNAL_URL ||
  process.env.NEXT_PUBLIC_API_BASE_URL ||
  "http://localhost:8000";

async function proxyToFastAPI(
  req: NextRequest,
  context: { params: { path: string[] } }
): Promise<NextResponse> {
  const session = await getServerSession(authOptions);
  const isDevBypass = process.env.NEXT_PUBLIC_DEV_BYPASS_AUTH === "true";

  let userEmail = session?.user?.email || "";
  let userName = session?.user?.name || "";

  if (!userEmail) {
    if (isDevBypass) {
      userEmail = req.headers.get("x-user-email") || "matt@matthewgurrola.com";
      userName = req.headers.get("x-user-name") || "Matt";
    } else {
      return NextResponse.json(
        { detail: "Authentication required. Please sign in with Google." },
        { status: 401 }
      );
    }
  }

  const joinedPath = (context.params.path || []).join("/");
  const search = req.nextUrl.search || "";
  const targetUrl = `${BACKEND_BASE}/api/${joinedPath}${search}`;

  const headers: Record<string, string> = {
    "X-User-Email": userEmail,
    "X-User-Name": userName || userEmail.split("@")[0],
    "X-API-Secret": process.env.SHARED_API_SECRET || "",
  };

  const contentType = req.headers.get("content-type");
  if (contentType) {
    headers["Content-Type"] = contentType;
  }

  const method = req.method.toUpperCase();
  const hasBody = !["GET", "HEAD"].includes(method);
  const bodyText = hasBody ? await req.text() : undefined;

  const isLongRunning =
    joinedPath.endsWith("/messages") || joinedPath.includes("/plaid/");
  const timeoutMs = isLongRunning ? 120_000 : 30_000;
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

  let upstreamRes: Response;
  try {
    upstreamRes = await fetch(targetUrl, {
      method,
      headers,
      body: bodyText && bodyText.length > 0 ? bodyText : undefined,
      cache: "no-store",
      signal: controller.signal,
    });
  } catch (err) {
    const isAbort = err instanceof Error && err.name === "AbortError";
    console.error(
      `Backend proxy ${isAbort ? "timeout" : "error"} for ${method} /api/${joinedPath}:`,
      err
    );
    return NextResponse.json(
      {
        detail: isAbort
          ? `Backend request timed out after ${timeoutMs / 1000}s.`
          : "Unable to reach the backend API. Make sure the backend service is running.",
      },
      { status: isAbort ? 504 : 502 }
    );
  } finally {
    clearTimeout(timeoutId);
  }

  if (upstreamRes.status === 204) {
    return new NextResponse(null, { status: 204 });
  }

  const resContentType =
    upstreamRes.headers.get("content-type") || "application/json";
  const resDisposition = upstreamRes.headers.get("content-disposition");
  const resBody = await upstreamRes.arrayBuffer();

  const outHeaders: Record<string, string> = {
    "Content-Type": resContentType,
  };
  if (resDisposition) {
    outHeaders["Content-Disposition"] = resDisposition;
  }

  return new NextResponse(resBody, {
    status: upstreamRes.status,
    headers: outHeaders,
  });
}

export async function GET(
  req: NextRequest,
  context: { params: { path: string[] } }
) {
  return proxyToFastAPI(req, context);
}

export async function POST(
  req: NextRequest,
  context: { params: { path: string[] } }
) {
  return proxyToFastAPI(req, context);
}

export async function PUT(
  req: NextRequest,
  context: { params: { path: string[] } }
) {
  return proxyToFastAPI(req, context);
}

export async function PATCH(
  req: NextRequest,
  context: { params: { path: string[] } }
) {
  return proxyToFastAPI(req, context);
}

export async function DELETE(
  req: NextRequest,
  context: { params: { path: string[] } }
) {
  return proxyToFastAPI(req, context);
}
