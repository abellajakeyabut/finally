import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants";

// Production: a static export (out/) that FastAPI serves on the same origin.
// Dev (`npm run dev`): proxy /api/* to the FastAPI server on :8000, so the
// browser still sees one origin and no CORS is needed.
const BACKEND = process.env.BACKEND_URL ?? "http://localhost:8000";

export default function config(phase: string): NextConfig {
  if (phase === PHASE_DEVELOPMENT_SERVER) {
    return {
      async rewrites() {
        return [{ source: "/api/:path*", destination: `${BACKEND}/api/:path*` }];
      },
    };
  }
  return { output: "export", images: { unoptimized: true } };
}
