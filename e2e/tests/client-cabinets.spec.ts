import { expect, test } from "@playwright/test";

test("owner creates a client and the client signs in on mobile", async ({ page }) => {
  await page.context().clearCookies();
  const ownerSession = await page.request.post("/api/auth/login", {
    data: { login: process.env.AURUM_E2E_LOGIN, password: process.env.AURUM_E2E_PASSWORD },
  });
  expect(ownerSession.ok()).toBeTruthy();
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/");
  const openMenu = page.getByRole("button", { name: /^(Открыть меню|Open menu)$/ });
  await openMenu.click();
  await page.getByRole("button", { name: /^(Клиенты|Clients)$/ }).click();
  const login = `mobile-client-${Date.now()}`;
  await page.getByLabel(/^(Логин|Username)$/).fill(login);
  await page.getByRole("button", { name: /^(Создать клиента|Create client)$/ }).click();
  const issued = page.getByRole("status").locator("code");
  await expect(issued).toBeVisible();
  const password = await issued.innerText();

  await openMenu.click();
  await page.getByRole("button", { name: /^(Выйти|Sign out)$/ }).click();
  const signIn = page.getByRole("button", { name: /^(Войти|Sign in)$/ });
  await expect(signIn).toBeVisible();
  await page.getByLabel(/^(Логин|Username)$/).fill(login);
  await page.getByLabel(/^(Пароль|Password)$/).fill(password);
  await signIn.click();
  await openMenu.click();
  await expect(page.getByRole("complementary").getByText(login, { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /^(Клиенты|Clients)$/ })).toHaveCount(0);
});
