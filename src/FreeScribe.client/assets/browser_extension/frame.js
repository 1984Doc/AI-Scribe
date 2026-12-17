/*
 * frame.js: runs in every frame of the EMR pages the floating panel is turned on for.
 * It remembers the text box the clinician clicked last, so "Insert into chart" puts
 * the note there even after a click on the panel has moved the focus.
 * Nothing is read from or sent anywhere: the box is only remembered in the page.
 * Part of FreeScribe, released under the AGPL-3.0 license.
 */
(() => {
  if (window.__fsFrame) return;
  window.__fsFrame = true;

  const editable = (el) => !!el && !el.disabled && !el.readOnly && (el.tagName === "TEXTAREA" ||
    (el.tagName === "INPUT" && /^(text|search|)$/i.test(el.type || "")) || el.isContentEditable);

  // Never print FreeScribe's panel, dictation bar or windows with the chart
  const hidePrint = () => {
    if (document.getElementById("freescribe-print-style")) return;
    const style = document.createElement("style");
    style.id = "freescribe-print-style";
    style.textContent = '@media print { [id^="freescribe-"][id$="-host"] { display: none !important; } }';
    (document.head || document.documentElement).appendChild(style);
  };
  hidePrint();
  document.addEventListener("DOMContentLoaded", hidePrint);
  // Also for print paths that ignore print styles: hide them around the print itself
  window.addEventListener("beforeprint", () => {
    for (const el of document.querySelectorAll('[id^="freescribe-"][id$="-host"]')) {
      el.dataset.fsPrintDisplay = el.style.display || "";
      el.style.setProperty("display", "none", "important");
    }
  });
  window.addEventListener("afterprint", () => {
    for (const el of document.querySelectorAll('[id^="freescribe-"][id$="-host"]')) {
      el.style.display = el.dataset.fsPrintDisplay || "";
      delete el.dataset.fsPrintDisplay;
    }
  });

  document.addEventListener("focusin", (event) => {
    const el = event.composedPath ? event.composedPath()[0] : event.target;
    // The panel's own boxes don't count
    const root = el && el.getRootNode && el.getRootNode();
    if (root && root.host && /^freescribe-/.test(root.host.id || "")) return;
    if (editable(el)) {
      window.__fsLastField = el;
      window.__fsLastAt = Date.now();
    }
  }, true);

  /* ------------------------------------------------------------ text shortcuts
   * Type a shortcut saved in FreeScribe (Tools > Text shortcuts) exactly as saved, then space
   * or Enter, and it becomes its text. The list comes from FreeScribe through the extension's
   * storage; nothing typed is read or sent anywhere. */
  let shortcuts = Object.create(null);
  const loadShortcuts = (value) => {
    shortcuts = Object.create(null);
    for (const item of (value && value.shortcuts) || []) {
      if (item && item.trigger && typeof item.text === "string") shortcuts[item.trigger] = item.text;
    }
  };
  try {
    chrome.storage.local.get("textShortcuts", (data) => loadShortcuts(data && data.textShortcuts));
    chrome.storage.onChanged.addListener((changes, area) => {
      if (area === "local" && changes.textShortcuts) loadShortcuts(changes.textShortcuts.newValue);
    });
  } catch (_error) { /* the extension was reloaded: this page keeps its last list */ }

  const FIELD = /\{\{|\}\}|\{([^{}\n]{1,60})\}/g;
  const BUILT_IN = ["date", "time"];
  const blanksOf = (text) => {
    const out = [];
    for (const m of text.matchAll(FIELD)) {
      const name = (m[1] || "").trim();
      if (name && !BUILT_IN.includes(name.toLowerCase()) && !out.includes(name)) out.push(name);
    }
    return out;
  };
  const fill = (text, answers) => text.replace(FIELD, (token, name) => {
    if (token === "{{") return "{";
    if (token === "}}") return "}";
    const key = name.trim();
    const now = new Date();
    if (key.toLowerCase() === "date") return now.toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" });
    if (key.toLowerCase() === "time") return now.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
    return (answers && answers[key]) || "";
  });
  const inFreeScribe = (el) => {
    const root = el && el.getRootNode && el.getRootNode();
    return !!(root && root.host && /^freescribe-/.test(root.host.id || ""));
  };

  // Where the trigger is: {trigger, el, start, end} for a text box, or {trigger, el, range} for rich text
  const triggerAt = (el) => {
    if (el.isContentEditable) {
      const sel = window.getSelection();
      if (!sel || !sel.isCollapsed || !sel.anchorNode || sel.anchorNode.nodeType !== Node.TEXT_NODE) return null;
      const before = sel.anchorNode.textContent.slice(0, sel.anchorOffset);
      const m = /(\S+)$/.exec(before);
      if (!m || !(m[1] in shortcuts)) return null;
      const range = document.createRange();
      range.setStart(sel.anchorNode, sel.anchorOffset - m[1].length);
      range.setEnd(sel.anchorNode, sel.anchorOffset);
      return { trigger: m[1], el, range };
    }
    const end = el.selectionStart;
    if (end == null || end !== el.selectionEnd) return null;
    const before = (el.value || "").slice(0, end);
    const m = /(\S+)$/.exec(before.slice(before.lastIndexOf("\n") + 1));
    if (!m || !(m[1] in shortcuts)) return null;
    return { trigger: m[1], el, start: end - m[1].length, end };
  };

  // Replaces the trigger with ``text`` the way typing would (so the page's undo and autosave see it)
  const replace = (found, text) => {
    const el = found.el;
    el.focus();
    if (el.isContentEditable) {
      const sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(found.range);
      if (!document.execCommand("insertText", false, text)) {
        found.range.deleteContents();
        found.range.insertNode(document.createTextNode(text));
      }
      return;
    }
    if (el.tagName === "INPUT") text = text.replace(/\s*\n\s*/g, " ");
    el.setSelectionRange(found.start, found.end);
    if (!document.execCommand("insertText", false, text)) {
      el.setRangeText(text, found.start, found.end, "end");
      el.dispatchEvent(new Event("input", { bubbles: true }));
    }
  };

  document.addEventListener("keydown", (event) => {
    if (event.defaultPrevented || event.isComposing || event.ctrlKey || event.altKey || event.metaKey) return;
    if (event.key !== " " && event.key !== "Enter") return;
    const el = event.composedPath ? event.composedPath()[0] : event.target;
    if (!editable(el) || inFreeScribe(el)) return;
    const found = triggerAt(el);
    if (!found) return;
    const body = shortcuts[found.trigger];
    const blanks = blanksOf(body);
    const single = el.tagName === "INPUT";
    const typed = event.key === " " ? " " : (single ? "" : "\n");
    if (!blanks.length) {
      const text = fill(body, {});
      replace(found, text);
      // The key still does its usual thing, except a second space after text that ends in one,
      // or Enter in a one-line box (that would submit the page's form)
      if ((event.key === " " && /\s$/.test(text)) || (event.key === "Enter" && single)) event.preventDefault();
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    askBlanks(found.trigger, body, blanks, (answers) => {
      if (answers === null) {
        const caret = el.isContentEditable ? null : found.end;
        el.focus();
        if (caret != null) el.setSelectionRange(caret, caret);
        if (typed) document.execCommand("insertText", false, typed);
        return;
      }
      const text = fill(body, answers);
      replace(found, /\s$/.test(text) ? text : text + typed);
    });
  }, true);

  // A small window over the page asking for each blank (such as {Reason})
  function askBlanks(trigger, body, blanks, done) {
    const old = document.getElementById("freescribe-shortcut-host");
    if (old) old.remove();
    const host = document.createElement("div");
    host.id = "freescribe-shortcut-host";
    host.style.cssText = "position:fixed;inset:0;z-index:2147483647;";
    const root = host.attachShadow({ mode: "open" });
    root.innerHTML = `
      <style>
        .back { position:fixed; inset:0; background:rgba(16,47,60,.25); display:flex; align-items:flex-start;
                justify-content:center; font:14px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif; }
        .box { margin-top:12vh; width:min(480px,92vw); background:#FBF9F3; color:#102F3C; border-radius:12px;
               box-shadow:0 12px 40px rgba(0,0,0,.25); padding:18px 20px 16px; }
        h2 { font-size:15px; margin:0 0 10px; }
        .preview { background:#F3F5EF; border-radius:8px; padding:8px 10px; margin-bottom:12px; white-space:pre-wrap; }
        label { display:block; font-weight:600; font-size:12px; margin-top:8px; }
        input { box-sizing:border-box; width:100%; margin-top:3px; padding:7px 9px; font:inherit; color:inherit;
                border:1px solid #D3DED7; border-radius:7px; background:#fff; }
        input:focus { outline:2px solid #007C66; outline-offset:-1px; }
        .row { display:flex; justify-content:flex-end; gap:8px; margin-top:16px; }
        button { font:inherit; border-radius:8px; padding:6px 14px; cursor:pointer; border:1px solid #D3DED7;
                 background:#F3F5EF; color:#102F3C; }
        button.ok { background:#007C66; border-color:#007C66; color:#fff; font-weight:600; }
      </style>
      <div class="back"><div class="box" role="dialog" aria-modal="true">
        <h2></h2><div class="preview"></div><div class="fields"></div>
        <div class="row"><button class="cancel" type="button">Cancel</button><button class="ok" type="button">Insert</button></div>
      </div></div>`;
    root.querySelector("h2").textContent = `Fill in ${trigger}`;
    const fields = root.querySelector(".fields");
    const inputs = blanks.map((name) => {
      const label = document.createElement("label");
      label.textContent = name;
      const input = document.createElement("input");
      input.type = "text";
      label.appendChild(input);
      fields.appendChild(label);
      return [name, input];
    });
    const answers = () => Object.fromEntries(inputs.map(([name, input]) => [name, input.value.trim()]));
    const preview = root.querySelector(".preview");
    const show = () => {
      const shown = Object.fromEntries(inputs.map(([name, input]) => [name, input.value.trim() || `[${name}]`]));
      preview.textContent = fill(body, shown);
    };
    let finished = false;
    const finish = (value) => {
      if (finished) return;
      finished = true;
      host.remove();
      done(value);
    };
    root.querySelector(".ok").addEventListener("click", () => finish(answers()));
    root.querySelector(".cancel").addEventListener("click", () => finish(null));
    root.addEventListener("keydown", (event) => {
      event.stopPropagation();          // the page's own shortcuts don't see these keys
      if (event.key === "Escape") { event.preventDefault(); finish(null); }
      if (event.key === "Enter") {
        event.preventDefault();
        const at = inputs.findIndex(([, input]) => input === root.activeElement);
        if (at >= 0 && at + 1 < inputs.length) inputs[at + 1][1].focus();
        else finish(answers());
      }
    });
    root.addEventListener("input", show);
    show();
    (document.body || document.documentElement).appendChild(host);
    inputs[0][1].focus();
  }
})();
