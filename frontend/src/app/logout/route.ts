import { NextResponse } from "next/server";
import { SESSION_COOKIE } from "@/lib/api/backendClient";
import { clearSession } from "@/lib/session";

/**
 * GET /logout: always signs out, clears the cookie and returns to the landing page.
 */
export async function GET(request: Request) {
  await clearSession();

  const response = NextResponse.redirect(new URL("/", request.url), 303);
  response.cookies.set(SESSION_COOKIE, "", { httpOnly: true, maxAge: 0, path: "/", sameSite: "lax" });
  response.headers.set("Cache-Control", "no-store");
  return response;
}
