import { JSDOM } from "jsdom";

// Tạo DOM trước khi React Testing Library được import; không cần server hay browser thật.
const dom = new JSDOM("<!doctype html><html><body></body></html>", {
  url: "http://localhost:5173",
});
Object.defineProperties(globalThis, {
  window: { value: dom.window, configurable: true },
  document: { value: dom.window.document, configurable: true },
  navigator: { value: dom.window.navigator, configurable: true },
  localStorage: { value: dom.window.localStorage, configurable: true },
  HTMLElement: { value: dom.window.HTMLElement, configurable: true },
  File: { value: dom.window.File, configurable: true },
  FormData: { value: dom.window.FormData, configurable: true },
  IS_REACT_ACT_ENVIRONMENT: { value: true, writable: true, configurable: true },
});
