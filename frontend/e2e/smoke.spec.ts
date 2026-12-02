import { test, expect } from "@playwright/test";
import path from "path";

test("STAGE Playwright smoke test: /login render & backend :8000 connectivity", async ({
  page,
  request,
}) => {
  const consoleErrors: string[] = [];
  const pageErrors: string[] = [];
  const failedRequests: string[] = [];

  page.on("console", (msg) => {
    if (msg.type() === "error") {
      consoleErrors.push(msg.text());
    }
  });
  page.on("pageerror", (err) => {
    pageErrors.push(String(err));
  });
  page.on("requestfailed", (req) => {
    failedRequests.push(`${req.method()} ${req.url()} -> ${req.failure()?.errorText || "failed"}`);
  });

  // 1. Verify frontend /login HTTP response and page render
  const loginRes = await page.goto("http://localhost:3000/login", {
    waitUntil: "networkidle",
  });
  expect(loginRes, "Expected HTTP response from http://localhost:3000/login").not.toBeNull();
  expect(loginRes!.status()).toBeLessThan(400);

  const title = await page.title();
  const h1Text = await page.locator("h1").innerText();
  await expect(page.locator("h1")).toBeVisible();

  const screenshotPath = path.join(process.cwd(), "test-results", "login-smoke.png");
  await page.screenshot({ path: screenshotPath, fullPage: true });

  // 2. Verify backend availability at http://localhost:8000
  const healthRes = await request.get("http://localhost:8000/health");
  const healthStatus = healthRes.status();
  const healthBody = await healthRes.json();

  console.log("SMOKE_TITLE:", title);
  console.log("SMOKE_H1:", h1Text);
  console.log("SMOKE_LOGIN_HTTP_STATUS:", loginRes!.status());
  console.log("SMOKE_BACKEND_HEALTH_STATUS:", healthStatus, JSON.stringify(healthBody));
  console.log("SMOKE_CONSOLE_ERRORS:", JSON.stringify(consoleErrors));
  console.log("SMOKE_PAGE_ERRORS:", JSON.stringify(pageErrors));
  console.log("SMOKE_FAILED_REQUESTS:", JSON.stringify(failedRequests));
  console.log("SMOKE_SCREENSHOT_PATH:", screenshotPath);

  expect(healthStatus).toBe(200);
  expect(healthBody.status).toBe("healthy");
  expect(pageErrors, `Uncaught page errors: ${pageErrors.join("; ")}`).toEqual([]);
  expect(consoleErrors, `Browser console errors: ${consoleErrors.join("; ")}`).toEqual([]);
});
