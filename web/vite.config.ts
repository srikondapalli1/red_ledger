import { defineConfig } from "vite";

const target = process.env.RL_WEB_API_TARGET ?? "http://127.0.0.1:8000";

export default defineConfig({
  server: {
    proxy: {
      "/api": target,
      "/v1/payments/check": {
        target,
        headers: { "X-Demo-Key": process.env.RL_WEB_GATE_DEMO_KEY ?? "change-me" },
      },
    },
  },
});
