import type { NextConfig } from "next";

const backend = process.env.BACKEND_URL ?? "http://localhost:8000";
const wsOrigin = process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8000";

// Next.js injects inline bootstrap scripts, so script-src needs 'unsafe-inline' unless a nonce-based
// proxy is added (see docs/DEPLOYMENT.md). Everything else is locked to same-origin.
const csp = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline'",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self' data:",
  `connect-src 'self' ${wsOrigin}`,
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "object-src 'none'",
].join("; ");

/**
 * Cache Components / partial prefetching are intentionally OFF: every page sits behind
 * authentication and renders on the client with TanStack Query, so build-time
 * prerendering of the shell brings no benefit and would require Suspense around
 * every time-dependent client hook. See docs/SYSTEM_ARCHITECTURE.md.
 */
const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  async rewrites() {
    // Same-origin API: auth cookies stay first-party and SameSite=Lax applies.
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
          // CSP only in production: the dev server relies on eval for fast refresh.
          ...(process.env.NODE_ENV === "production" ? [{ key: "Content-Security-Policy", value: csp }] : []),
        ],
      },
    ];
  },
};

export default nextConfig;
