// Behavioural test for gateway/static/theme.js using a minimal fake DOM (run: node tests/theme_behaviour.js)
const fs = require("fs"), vm = require("vm"), assert = require("assert");
function run({stored = null, prefersDark = false, storageBlocked = false} = {}) {
  const attrs = {}, btnAttrs = {}, listeners = {}, store = stored ? {"lsc-theme": stored} : {};
  const btn = {textContent: "", setAttribute: (k, v) => { btnAttrs[k] = v; }, addEventListener: (e, f) => { btn.click = f; }};
  const ctx = {
    document: {documentElement: {setAttribute: (k, v) => { attrs[k] = v; }, getAttribute: (k) => attrs[k]},
               getElementById: (id) => id === "theme-toggle" ? btn : null,
               addEventListener: (e, f) => { listeners[e] = f; }},
    localStorage: storageBlocked ? {getItem() { throw new Error("blocked"); }, setItem() { throw new Error("blocked"); }}
                                 : {getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; }},
    matchMedia: () => ({matches: prefersDark}),
  };
  ctx.window = ctx; vm.createContext(ctx);
  vm.runInContext(fs.readFileSync("gateway/static/theme.js", "utf8"), ctx);
  listeners.DOMContentLoaded();
  return {attrs, btn, btnAttrs, store};
}
// follows the system preference on first visit
assert.strictEqual(run({prefersDark: false}).attrs["data-theme"], "light");
assert.strictEqual(run({prefersDark: true}).attrs["data-theme"], "dark");
// a saved choice beats the system preference
assert.strictEqual(run({stored: "light", prefersDark: true}).attrs["data-theme"], "light");
assert.strictEqual(run({stored: "dark", prefersDark: false}).attrs["data-theme"], "dark");
assert.strictEqual(run({stored: "junk", prefersDark: false}).attrs["data-theme"], "light");   // ignore bad values
// the button flips dark <-> light, relabels itself and remembers the choice
const r = run({prefersDark: false});
assert.ok(/Dark mode/.test(r.btn.textContent));
r.btn.click();
assert.strictEqual(r.attrs["data-theme"], "dark");
assert.ok(/Light mode/.test(r.btn.textContent));
assert.strictEqual(r.btnAttrs["aria-pressed"], "true");
assert.strictEqual(r.store["lsc-theme"], "dark");
r.btn.click();
assert.strictEqual(r.attrs["data-theme"], "light");
assert.ok(/Dark mode/.test(r.btn.textContent));
assert.strictEqual(r.btnAttrs["aria-pressed"], "false");
assert.strictEqual(r.store["lsc-theme"], "light");
// works even when storage is blocked (private mode)
const b = run({storageBlocked: true, prefersDark: true});
assert.strictEqual(b.attrs["data-theme"], "dark");
b.btn.click();
assert.strictEqual(b.attrs["data-theme"], "light");
console.log("theme.js: all behaviour checks passed");
