import { request, type FullConfig } from "@playwright/test";

/** Sign in to the isolated test instance and save owner session state for Playwright. */
export default async function setup(config: FullConfig) {
  const api = await request.newContext({ baseURL: config.projects[0].use.baseURL });
  try {
    const response = await api.post("/api/auth/login", {
      data: { login: process.env.AURUM_E2E_LOGIN, password: process.env.AURUM_E2E_PASSWORD },
    });
    if (!response.ok()) throw new Error(`E2E owner login failed (${response.status()})`);
    await api.storageState({ path: "test-results/owner.json" });
  } finally {
    await api.dispose();
  }
}
