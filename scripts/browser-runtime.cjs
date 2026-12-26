"use strict";

const fs = require("node:fs");
const path = require("node:path");

const root = path.resolve(__dirname, "..");

function fileExists(filename) {
  try {
    return fs.statSync(filename).isFile();
  } catch (error) {
    if (["ENOENT", "ENOTDIR"].includes(error.code)) return false;
    throw error;
  }
}

function browserRuntime(options = {}) {
  const env = options.env ?? process.env;
  const platform = options.platform ?? process.platform;
  const resolve = options.resolve ?? require.resolve;
  const load = options.load ?? require;
  const isFile = options.isFile ?? fileExists;
  const candidates = env.DESKBOT_PLAYWRIGHT_MODULE ? [env.DESKBOT_PLAYWRIGHT_MODULE] : [
    "playwright",
    path.join(root, "tmp/agent-development/browser-runtime/node_modules/playwright"),
    path.join(root, "tmp/browser-runtime/node_modules/playwright"),
  ];
  let resolved;
  for (const candidate of candidates) {
    try {
      resolved = resolve(candidate);
      break;
    } catch (error) {
      if (error.code !== "MODULE_NOT_FOUND") throw error;
    }
  }
  if (!resolved) throw new Error("Playwright was not found. Set DESKBOT_PLAYWRIGHT_MODULE to an existing installation.");
  const { chromium } = load(resolved);
  if (typeof chromium?.executablePath !== "function" || typeof chromium?.launch !== "function") {
    throw new Error("The selected Playwright installation has no Chromium API.");
  }

  const explicit = env.DESKBOT_BROWSER_EXECUTABLE || env.DESKBOT_BROWSER_PATH;
  if (explicit) {
    if (!isFile(explicit)) throw new Error("The configured browser executable does not exist. Check DESKBOT_BROWSER_EXECUTABLE or DESKBOT_BROWSER_PATH.");
    return { chromium, launchOptions: { executablePath: explicit } };
  }
  if (isFile(chromium.executablePath())) return { chromium, launchOptions: {} };
  if (platform === "win32") {
    for (const folder of [env["ProgramFiles(x86)"], env.ProgramFiles, env.LOCALAPPDATA].filter(Boolean)) {
      for (const suffix of ["Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"]) {
        const executablePath = path.join(folder, suffix);
        if (isFile(executablePath)) return { chromium, launchOptions: { executablePath } };
      }
    }
  }
  throw new Error("No browser executable was found. Set DESKBOT_BROWSER_EXECUTABLE to an existing browser, or install Playwright Chromium.");
}

module.exports = { browserRuntime };
