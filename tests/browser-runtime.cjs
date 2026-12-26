"use strict";

const assert = require("node:assert/strict");
const path = require("node:path");
const test = require("node:test");
const { browserRuntime } = require("../scripts/browser-runtime.cjs");

function fixture(overrides = {}) {
  const attempts = [];
  const chromium = { executablePath: () => "bundled-chromium", launch() {} };
  const options = {
    env: {}, platform: "linux",
    resolve: name => { attempts.push(name); return name; },
    load: () => ({ chromium }),
    isFile: name => name === "bundled-chromium",
    ...overrides,
  };
  return { attempts, chromium, options };
}

test("normal Playwright resolution keeps its bundled browser", () => {
  const f = fixture();
  const runtime = browserRuntime(f.options);
  assert.equal(runtime.chromium, f.chromium);
  assert.deepEqual(runtime.launchOptions, {});
  assert.deepEqual(f.attempts, ["playwright"]);
});

test("existing project installations are discovered without environment setup", () => {
  const f = fixture();
  f.options.resolve = name => {
    f.attempts.push(name);
    if (name === "playwright") throw Object.assign(new Error("missing"), { code: "MODULE_NOT_FOUND" });
    return name;
  };
  browserRuntime(f.options);
  assert.equal(f.attempts.length, 2);
  assert.match(f.attempts[1].replaceAll("\\", "/"), /tmp\/agent-development\/browser-runtime\/node_modules\/playwright$/);
});

test("explicit module and browser settings take precedence", () => {
  const f = fixture({
    env: { DESKBOT_PLAYWRIGHT_MODULE: "custom-module", DESKBOT_BROWSER_EXECUTABLE: "custom-browser" },
    isFile: name => name === "custom-browser",
  });
  assert.deepEqual(browserRuntime(f.options).launchOptions, { executablePath: "custom-browser" });
  assert.deepEqual(f.attempts, ["custom-module"]);
});

test("CSI browser path remains a supported alias", () => {
  const f = fixture({ env: { DESKBOT_BROWSER_PATH: "csi-browser" }, isFile: name => name === "csi-browser" });
  assert.equal(browserRuntime(f.options).launchOptions.executablePath, "csi-browser");
});

test("Windows reuses an installed Edge when bundled Chromium is absent", () => {
  const browser = path.join("program-files", "Microsoft/Edge/Application/msedge.exe");
  const f = fixture({ platform: "win32", env: { ProgramFiles: "program-files" }, isFile: name => name === browser });
  assert.equal(browserRuntime(f.options).launchOptions.executablePath, browser);
});

test("an invalid explicit browser fails without silently choosing another", () => {
  const f = fixture({ env: { DESKBOT_BROWSER_EXECUTABLE: "missing" } });
  assert.throws(() => browserRuntime(f.options), /configured browser executable/);
});

test("an invalid explicit module fails without searching other installations", () => {
  const f = fixture({ env: { DESKBOT_PLAYWRIGHT_MODULE: "missing" } });
  f.options.resolve = name => {
    f.attempts.push(name);
    throw Object.assign(new Error("missing"), { code: "MODULE_NOT_FOUND" });
  };
  assert.throws(() => browserRuntime(f.options), /DESKBOT_PLAYWRIGHT_MODULE/);
  assert.deepEqual(f.attempts, ["missing"]);
});

test("module loading errors propagate after resolution", () => {
  const error = Object.assign(new Error("broken dependency"), { code: "MODULE_NOT_FOUND" });
  const f = fixture({ load: () => { throw error; } });
  assert.throws(() => browserRuntime(f.options), candidate => candidate === error);
});

test("a missing browser produces an actionable error", () => {
  const f = fixture({ isFile: () => false });
  assert.throws(() => browserRuntime(f.options), /DESKBOT_BROWSER_EXECUTABLE/);
});
