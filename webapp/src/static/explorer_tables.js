/* Visual editors for two kinds of text file in the explorer's viewer window (templates/viewer_text_modal.html):
   a table for .csv and .tsv files (cells to type in, rows and columns added, moved and removed by right click) and a list of
   sources for .bib files (pick a source, edit its type, key and fields as rows, add a field from the ones its type uses).
   Both save the file as text again with Save or Ctrl+S; "Edit as text" in the window's ⋯ menu opens the plain text editor.
   Untouched sources are written back exactly as they were, so a bibliography made elsewhere (Zotero, LaTeX) keeps its look.
   The parsers at the top are plain functions (tests/test_explorer_visual_editors.py runs them in node). */
(function (root) {
    "use strict";

    /* CSV ------------------------------------------------------------------------------------------------------------ */
    function sniff(text) {
        const first = text.split(/\r?\n/, 1)[0] || "";
        let best = ",", most = -1;
        for (const d of [",", ";", "\t"]) {
            let n = 0, quoted = false;
            for (const ch of first) { if (ch === '"') quoted = !quoted; else if (ch === d && !quoted) n += 1; }
            if (n > most) { most = n; best = d; }
        }
        return best;
    }

    function parseCsv(text, delimiter) {
        const d = delimiter || sniff(text);
        const eol = /\r\n/.test(text) ? "\r\n" : "\n";
        const rows = [];
        let row = [], cell = "", quoted = false, i = 0, any = false;
        while (i < text.length) {
            const ch = text[i];
            if (quoted) {
                if (ch === '"' && text[i + 1] === '"') { cell += '"'; i += 2; continue; }
                if (ch === '"') { quoted = false; i += 1; continue; }
                cell += ch; i += 1; continue;
            }
            if (ch === '"' && cell === "") { quoted = true; any = true; i += 1; continue; }
            if (ch === d) { row.push(cell); cell = ""; any = true; i += 1; continue; }
            if (ch === "\r" && text[i + 1] === "\n") { i += 1; continue; }
            if (ch === "\n") { row.push(cell); rows.push(row); row = []; cell = ""; any = false; i += 1; continue; }
            cell += ch; any = true; i += 1;
        }
        if (any || cell !== "" || row.length) { row.push(cell); rows.push(row); }
        const width = rows.reduce((w, r) => Math.max(w, r.length), 0);
        rows.forEach((r) => { while (r.length < width) r.push(""); });
        return { rows, delimiter: d, eol, trailing: /\n$/.test(text) || text === "" };
    }

    function csvCell(value, d) {
        return /["\r\n]/.test(value) || value.includes(d) || /^\s|\s$/.test(value) ? '"' + value.replace(/"/g, '""') + '"' : value;
    }

    function writeCsv(table) {
        const d = table.delimiter || ",", eol = table.eol || "\n";
        const body = table.rows.map((r) => r.map((c) => csvCell(String(c == null ? "" : c), d)).join(d)).join(eol);
        return body + (table.rows.length && table.trailing !== false ? eol : "");
    }

    /* BibTeX ---------------------------------------------------------------------------------------------------------- */
    const RAW_TYPES = ["comment", "preamble", "string"];

    function matching(text, at) { // `at` is on an opening brace or parenthesis: the index of its partner, or -1
        const open = text[at], close = open === "(" ? ")" : "}";
        let depth = 0;
        for (let i = at; i < text.length; i += 1) {
            const ch = text[i];
            if (ch === "\\") { i += 1; continue; }
            if (ch === "{" || (open === "(" && ch === "(")) depth += 1;
            else if (ch === "}" || (open === "(" && ch === ")")) { depth -= 1; if (depth === 0 && ch === close) return i; }
        }
        return -1;
    }

    function skip(text, i) { while (i < text.length && /\s/.test(text[i])) i += 1; return i; }

    // One value: braced, quoted or a bare word, joined with # (kept as written when it is not a single braced or quoted part).
    function readValue(text, i, close) {
        const start = i, parts = [];
        for (;;) {
            i = skip(text, i);
            const ch = text[i];
            if (ch === "{") {
                const end = matching(text, i);
                if (end < 0) throw new Error("A brace is never closed");
                parts.push({ kind: "brace", text: text.slice(i + 1, end) });
                i = end + 1;
            } else if (ch === '"') {
                let j = i + 1, depth = 0;
                for (; j < text.length; j += 1) {
                    if (text[j] === "\\") { j += 1; continue; }
                    if (text[j] === "{") depth += 1;
                    else if (text[j] === "}") depth -= 1;
                    else if (text[j] === '"' && depth <= 0) break;
                }
                if (j >= text.length) throw new Error("A quotation mark is never closed");
                parts.push({ kind: "quote", text: text.slice(i + 1, j) });
                i = j + 1;
            } else {
                const m = /^[^\s,#{}()"=]+/.exec(text.slice(i));
                if (!m) throw new Error("A field has no value");
                parts.push({ kind: "bare", text: m[0] });
                i += m[0].length;
            }
            i = skip(text, i);
            if (text[i] === "#") { i += 1; continue; }
            if (text[i] === "," || text[i] === close) break;
            throw new Error("Something unexpected after a value");
        }
        const raw = text.slice(start, i).trim();
        const value = parts.length === 1 && parts[0].kind !== "bare" ? parts[0].text : parts.length === 1 ? parts[0].text : raw;
        return { value, raw, bare: parts.length !== 1 || parts[0].kind === "bare", end: i };
    }

    function parseBib(text) {
        const blocks = []; // {raw} for anything kept as it is, {entry} for a source
        let i = 0, last = 0;
        while (i < text.length) {
            const at = text.indexOf("@", i);
            if (at < 0) break;
            const m = /^@\s*([A-Za-z]+)\s*([{(])/.exec(text.slice(at));
            if (!m) { i = at + 1; continue; }
            if (at > last) blocks.push({ raw: text.slice(last, at) });
            const type = m[1], openAt = at + m[0].length - 1, close = m[2] === "(" ? ")" : "}";
            if (RAW_TYPES.includes(type.toLowerCase())) {
                const end = matching(text, openAt);
                if (end < 0) throw new Error("@" + type + " is never closed");
                blocks.push({ raw: text.slice(at, end + 1) });
                i = last = end + 1;
                continue;
            }
            let j = skip(text, openAt + 1);
            const keyEnd = text.slice(j).search(/[,\s}]/);
            if (keyEnd < 0) throw new Error("A source has no key");
            const key = text.slice(j, j + keyEnd);
            j = skip(text, j + keyEnd);
            const fields = [];
            if (text[j] === ",") j += 1;
            for (;;) {
                j = skip(text, j);
                if (text[j] === close) break;
                if (j >= text.length) throw new Error("The source " + key + " is never closed");
                const nm = /^([A-Za-z][\w:.+-]*)\s*=/.exec(text.slice(j));
                if (!nm) throw new Error("A field of " + key + " has no name");
                j += nm[0].length;
                const v = readValue(text, j, close);
                fields.push({ name: nm[1].toLowerCase(), value: v.value, raw: v.raw, bare: v.bare, was: v.value });
                j = v.end;
                if (text[j] === ",") j += 1;
            }
            const source = text.slice(at, j + 1);
            blocks.push({ entry: { type: type.toLowerCase(), key, fields, source, was: { type: type.toLowerCase(), key } } });
            i = last = j + 1;
        }
        if (last < text.length) blocks.push({ raw: text.slice(last) });
        return blocks;
    }

    function untouched(e) {
        return e.source && e.type === e.was.type && e.key === e.was.key && !e.changed;
    }

    function writeEntry(e) {
        if (untouched(e)) return e.source;
        const width = e.fields.reduce((w, f) => Math.max(w, f.name.length), 0);
        const lines = e.fields.filter((f) => f.name && String(f.value).trim() !== "").map((f) => {
            const keep = f.bare && f.value === f.was; // a bare word or joined parts (month = jan) stay as written
            return "  " + f.name.padEnd(width) + " = " + (keep ? f.raw : "{" + f.value + "}");
        });
        return "@" + e.type + "{" + e.key + (lines.length ? ",\n" + lines.join(",\n") + "\n" : "\n") + "}";
    }

    function writeBib(blocks) {
        let out = "";
        blocks.forEach((b) => {
            if (b.raw !== undefined) { out += b.raw; return; }
            if (out && !/\n\s*$/.test(out)) out += "\n\n";
            out += writeEntry(b.entry);
        });
        return out && !out.endsWith("\n") ? out + "\n" : out;
    }

    // The types offered and the fields each one uses most (biblatex names; the old BibTeX ones are read too).
    const BIB_TYPES = {
        article: ["author", "title", "journaltitle", "year", "volume", "number", "pages", "doi"],
        book: ["author", "title", "year", "publisher", "location", "edition", "isbn"],
        incollection: ["author", "title", "booktitle", "editor", "year", "publisher", "location", "pages"],
        inproceedings: ["author", "title", "booktitle", "year", "pages", "publisher", "doi"],
        thesis: ["author", "title", "type", "institution", "year"],
        report: ["author", "title", "institution", "year", "number"],
        online: ["author", "title", "url", "urldate", "year"],
        misc: ["author", "title", "year", "howpublished", "note"],
    };
    const MORE_FIELDS = ["subtitle", "date", "month", "editor", "translator", "series", "chapter", "pages", "pagetotal", "address", "journal",
        "school", "keywords", "abstract", "note", "language", "url", "urldate", "doi", "isbn", "issn", "shorthand", "origdate"];
    const LONG_FIELDS = ["abstract", "note", "annotation"];
    // Plain names beside the fields' own (shown small), so nobody needs to know biblatex to fill one in.
    const LABELS = { author: "Author", editor: "Editor", translator: "Translator", title: "Title", subtitle: "Subtitle", journaltitle: "Journal",
        journal: "Journal", booktitle: "Book title", year: "Year", date: "Date", origdate: "First published", month: "Month", volume: "Volume",
        number: "Number", pages: "Pages", pagetotal: "Pages in all", chapter: "Chapter", publisher: "Publisher", location: "Place",
        address: "Place", edition: "Edition", series: "Series", isbn: "ISBN", issn: "ISSN", doi: "DOI", url: "Web address", urldate: "Visited on",
        institution: "Institution", school: "School", type: "Kind", howpublished: "How published", note: "Note", abstract: "Abstract",
        keywords: "Keywords", language: "Language", shorthand: "Short form" };
    const TYPE_LABELS = { article: "Article", book: "Book", incollection: "Chapter in a book", inproceedings: "Conference paper", thesis: "Thesis",
        report: "Report", online: "Web page", misc: "Other" };

    const api = { sniff, parseCsv, writeCsv, parseBib, writeBib, writeEntry, BIB_TYPES };
    if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }
    root.ccTables = api;

    /* The windows ------------------------------------------------------------------------------------------------------ */
    const t = (text, vars) => (typeof root.t === "function" ? root.t(text, vars) : text);
    const toast = (message, variant, level) => { root.cd.toast({ message, variant, level }); };
    const footerOf = () => document.getElementById("modal-footer") || document;
    const el = (tag, attrs, ...kids) => {
        const node = document.createElement(tag);
        Object.entries(attrs || {}).forEach(([k, v]) => {
            if (k === "class") node.className = v;
            else if (k === "text") node.textContent = v;
            else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
            else if (v !== false && v != null) node.setAttribute(k, v === true ? "" : v);
        });
        kids.flat().forEach((kid) => { if (kid != null) node.append(kid); });
        return node;
    };
    const iconEl = (name) => root.cd.icon(name, "icon-sm");

    async function saveText(path, text) {
        const response = await fetch("/explorer/files/save-text", { method: "POST", headers: { "Content-Type": "application/json", "X-Requested-With": "fetch" },
            body: JSON.stringify({ path, text }) });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(data.error || t("Not saved"));
    }

    // What both editors share: the status line, Save and Ctrl+S, a guard against closing with changes not saved.
    function saver(box, label, serialize, describe) {
        const status = footerOf().querySelector("[data-ce-status]"), button = footerOf().querySelector("[data-ce-save]");
        let saved = serialize();
        const dirty = () => serialize() !== saved;
        const mark = () => { if (status) status.textContent = label + (describe ? " · " + describe() : "") + (dirty() ? " · " + t("not saved") : ""); };
        async function save() {
            if (!button || button.disabled || box.hasAttribute("data-readonly")) return;
            button.disabled = true;
            const text = serialize();
            try { await saveText(box.dataset.path, text); saved = text; toast(t("Saved"), undefined, "quiet"); }
            catch (err) { toast(err.message, "error"); }
            button.disabled = false;
            mark();
        }
        if (button) button.addEventListener("click", save);
        // Ctrl+S anywhere while the window is open: after a right-click menu the caret is no longer in the editor.
        const keys = (e) => {
            if (!box.isConnected) { document.removeEventListener("keydown", keys, true); return; }
            if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "s") { e.preventDefault(); e.stopPropagation(); save(); }
        };
        document.addEventListener("keydown", keys, true);
        // Done or closing the window keeps what was typed: changes not saved yet are saved as it goes.
        const watch = new MutationObserver(() => {
            if (box.isConnected) return;
            watch.disconnect();
            if (dirty() && !box.hasAttribute("data-readonly")) saveText(box.dataset.path, serialize()).then(() => toast(t("Saved"))).catch((err) => toast(err.message, "error"));
        });
        watch.observe(document.body, { childList: true, subtree: true });
        return { mark, dirty };
    }

    /* Table ---------------------------------------------------------------------------------------------------------- */
    const CELLS_MOST = 40000; // past this the table is too big to type in comfortably: the text editor takes it

    function wireTable(box) {
        if (box.dataset.wired) return;
        box.dataset.wired = "1";
        const readOnly = box.hasAttribute("data-readonly");
        const source = box.querySelector(".tbl-source");
        const table = parseCsv(source.value, box.dataset.ext === "tsv" ? "\t" : "");
        if (!table.rows.length) table.rows.push(["", ""], ["", ""]);
        const width = () => (table.rows[0] || []).length;
        if (table.rows.length * width() > CELLS_MOST) {
            box.append(el("p", { class: "tbl-note", text: t("This table is too big to edit cell by cell. Edit it as text from the ⋯ menu.") }));
            return;
        }
        const grid = el("table", { class: "tbl-grid", role: "grid" });
        const scroller = el("div", { class: "tbl-scroll" }, grid);
        const label = box.dataset.label || "Table";
        const state = saver(box, label, () => writeCsv(table), () => t("%(r)s rows, %(c)s columns", { r: table.rows.length, c: width() }));
        const letters = (n) => { let s = ""; n += 1; while (n > 0) { const m = (n - 1) % 26; s = String.fromCharCode(65 + m) + s; n = Math.floor((n - 1) / 26); } return s; };
        let focus = null; // [row, column] to put the caret back after a redraw

        function draw() {
            grid.replaceChildren();
            const head = el("tr", {}, el("th", { class: "tbl-corner", "aria-hidden": "true" }));
            for (let c = 0; c < width(); c += 1) head.append(el("th", { class: "tbl-col", scope: "col", "data-col": c, text: letters(c) }));
            grid.append(el("thead", {}, head));
            const body = el("tbody");
            table.rows.forEach((row, r) => {
                const tr = el("tr", { class: r === 0 ? "tbl-first" : "" }, el("th", { class: "tbl-row", scope: "row", "data-row": r, text: String(r + 1) }));
                row.forEach((value, c) => {
                    const input = el("input", { class: "tbl-cell", value, "data-row": r, "data-col": c, "aria-label": letters(c) + (r + 1), readonly: readOnly, spellcheck: "false" });
                    input.value = value;
                    tr.append(el("td", {}, input));
                });
                body.append(tr);
            });
            grid.append(body);
            state.mark();
            if (focus) { const at = cell(focus[0], focus[1]); if (at) at.focus(); focus = null; }
        }
        const cell = (r, c) => grid.querySelector('.tbl-cell[data-row="' + r + '"][data-col="' + c + '"]');
        const change = (fn, r, c) => { fn(); focus = [Math.max(0, Math.min(r, table.rows.length - 1)), Math.max(0, Math.min(c, width() - 1))]; draw(); };
        const addRow = (at) => change(() => table.rows.splice(at, 0, new Array(width()).fill("")), at, 0);
        const addCol = (at) => change(() => table.rows.forEach((row) => row.splice(at, 0, "")), 0, at);
        const dropRow = (at) => change(() => { table.rows.splice(at, 1); if (!table.rows.length) table.rows.push(new Array(Math.max(1, width())).fill("")); }, at, 0);
        const dropCol = (at) => change(() => { if (width() > 1) table.rows.forEach((row) => row.splice(at, 1)); }, 0, at);
        const moveRow = (at, by) => { const to = at + by; if (to < 0 || to >= table.rows.length) return; change(() => { const [r] = table.rows.splice(at, 1); table.rows.splice(to, 0, r); }, to, 0); };
        const sortBy = (c, down) => change(() => {
            const [first, ...rest] = table.rows;
            const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });
            rest.sort((a, b) => collator.compare(a[c], b[c]) * (down ? -1 : 1));
            table.rows = [first, ...rest];
        }, 1, c);

        grid.addEventListener("input", (e) => {
            const input = e.target.closest(".tbl-cell");
            if (!input) return;
            table.rows[+input.dataset.row][+input.dataset.col] = input.value;
            state.mark();
        });
        grid.addEventListener("keydown", (e) => {
            const input = e.target.closest(".tbl-cell");
            if (!input || readOnly) return;
            const r = +input.dataset.row, c = +input.dataset.col;
            const go = (rr, cc) => { const at = cell(rr, cc); if (at) { e.preventDefault(); at.focus(); at.select(); } };
            if (e.key === "Enter" || (e.key === "ArrowDown" && !e.altKey)) {
                if (r === table.rows.length - 1 && e.key === "Enter") { e.preventDefault(); addRow(r + 1); focus = null; cell(r + 1, c).focus(); return; }
                go(r + 1, c);
            } else if (e.key === "ArrowUp" && !e.altKey) go(r - 1, c);
            else if (e.key === "Tab" && !e.shiftKey && r === table.rows.length - 1 && c === width() - 1) { e.preventDefault(); addRow(r + 1); }
            else if (e.altKey && (e.key === "ArrowUp" || e.key === "ArrowDown")) { e.preventDefault(); moveRow(r, e.key === "ArrowUp" ? -1 : 1); }
        });
        grid.addEventListener("focusin", (e) => {
            const input = e.target.closest(".tbl-cell");
            grid.querySelectorAll(".is-here").forEach((n) => n.classList.remove("is-here"));
            if (!input) return;
            grid.querySelector('.tbl-row[data-row="' + input.dataset.row + '"]')?.classList.add("is-here");
            grid.querySelector('.tbl-col[data-col="' + input.dataset.col + '"]')?.classList.add("is-here");
        });

        // Right click on a cell, a row number or a column letter: what can be done with its row and column.
        if (!readOnly && root.cd && root.cd.contextMenu) {
            root.cd.contextMenu(grid, (target) => {
                const at = target.closest("[data-row], [data-col]");
                if (!at) return null;
                const r = at.dataset.row != null ? +at.dataset.row : -1, c = at.dataset.col != null ? +at.dataset.col : -1;
                const rows = r >= 0 ? [
                    { icon: "arrow-up-to-line", label: t("Insert a row above"), onSelect: () => addRow(r) },
                    { icon: "arrow-down-to-line", label: t("Insert a row below"), onSelect: () => addRow(r + 1) },
                    { icon: "arrow-up", label: t("Move the row up"), key: "Alt+↑", onSelect: () => moveRow(r, -1) },
                    { icon: "arrow-down", label: t("Move the row down"), key: "Alt+↓", onSelect: () => moveRow(r, 1) },
                ] : [];
                const cols = c >= 0 ? [
                    { icon: "arrow-left-to-line", label: t("Insert a column left"), onSelect: () => addCol(c) },
                    { icon: "arrow-right-to-line", label: t("Insert a column right"), onSelect: () => addCol(c + 1) },
                    { icon: "arrow-down-a-z", label: t("Sort by this column, A to Z"), onSelect: () => sortBy(c, false) },
                    { icon: "arrow-up-z-a", label: t("Sort by this column, Z to A"), onSelect: () => sortBy(c, true) },
                ] : [];
                const drops = [r >= 0 && { icon: "trash", label: t("Delete the row"), danger: true, onSelect: () => dropRow(r) },
                    c >= 0 && width() > 1 && { icon: "trash", label: t("Delete the column"), danger: true, onSelect: () => dropCol(c) }].filter(Boolean);
                const groups = [rows, cols, drops].filter((g) => g.length);
                return { entries: groups.flatMap((g, n) => (n ? [null, ...g] : g)), label: t("Table") };
            });
        }

        const bar = readOnly ? null : el("div", { class: "tbl-bar" },
            el("button", { type: "button", class: "btn ghost", onclick: () => addRow(table.rows.length) }, iconEl("plus"), t("Row")),
            el("button", { type: "button", class: "btn ghost", onclick: () => addCol(width()) }, iconEl("plus"), t("Column")),
            el("span", { class: "tbl-hint", text: t("Right click a cell for more. Enter goes down, Tab goes right.") }));
        box.append(...[bar, scroller].filter(Boolean));
        draw();
        const firstCell = cell(0, 0);
        if (firstCell && !readOnly) firstCell.focus();
    }

    /* Bibliography --------------------------------------------------------------------------------------------------- */
    function wireBib(box) {
        if (box.dataset.wired) return;
        box.dataset.wired = "1";
        const readOnly = box.hasAttribute("data-readonly");
        const source = box.querySelector(".bib-source");
        let blocks;
        try { blocks = parseBib(source.value); }
        catch (err) {
            box.append(el("p", { class: "tbl-note", text: t("This file could not be read as a bibliography (%(why)s). Edit it as text from the ⋯ menu.", { why: err.message }) }));
            return;
        }
        const entries = () => blocks.filter((b) => b.entry).map((b) => b.entry);
        const label = box.dataset.label || "Bibliography";
        const state = saver(box, label, () => writeBib(blocks), () => t("%(n)s sources", { n: entries().length }));
        let chosen = entries()[0] || null, query = "";

        const field = (e, name) => (e.fields.find((f) => f.name === name) || {}).value || "";
        const plain = (s) => String(s).replace(/[{}]/g, "").replace(/\\[a-zA-Z]+\s*/g, "").trim();
        const who = (e) => plain(field(e, "author") || field(e, "editor")).split(/\s+and\s+/i).map((n) => n.split(",")[0].trim().split(/\s+/).pop()).filter(Boolean);
        const year = (e) => (plain(field(e, "year") || field(e, "date")).match(/\d{4}/) || [""])[0];

        const search = el("input", { type: "search", class: "bib-search", placeholder: t("Search sources"), "aria-label": t("Search sources") });
        const list = el("div", { class: "bib-list", role: "listbox", "aria-label": t("Sources") });
        const form = el("div", { class: "bib-form" });
        const add = readOnly ? null : el("button", { type: "button", class: "btn ghost bib-add", onclick: () => newSource() }, iconEl("plus"), t("Source"));
        const side = el("div", { class: "bib-side" }, el("div", { class: "bib-side-head" }, search, add), list);
        box.append(side, form);

        function drawList() {
            list.replaceChildren();
            const words = query.toLowerCase().split(/\s+/).filter(Boolean);
            const shown = entries().filter((e) => { const hay = (e.key + " " + e.fields.map((f) => f.value).join(" ")).toLowerCase(); return words.every((w) => hay.includes(w)); });
            if (!shown.length) list.append(el("p", { class: "bib-empty", text: entries().length ? t("No source matches") : t("No sources yet. Add one with + Source.") }));
            shown.forEach((e) => {
                const names = who(e), by = names.length > 2 ? names[0] + " et al." : names.join(" & ");
                list.append(el("button", { type: "button", class: "bib-item" + (e === chosen ? " is-current" : ""), role: "option", "aria-selected": e === chosen ? "true" : "false",
                    onclick: () => { chosen = e; drawList(); drawForm(); } },
                el("span", { class: "bib-item-key", text: e.key || t("(no key)") }),
                el("span", { class: "bib-item-by", text: [by, year(e)].filter(Boolean).join(", ") }),
                el("span", { class: "bib-item-title", text: plain(field(e, "title")) })));
            });
            state.mark();
        }

        const touch = (e) => { e.changed = true; drawList(); };
        function row(name, control, onRemove) {
            const plainName = LABELS[name] ? t(LABELS[name]) : name;
            return el("div", { class: "vi-row bib-row" }, el("label", { class: "vi-label bib-label", title: name },
                el("span", { text: plainName }), plainName.toLowerCase() !== name.toLowerCase() && name ? el("small", { class: "bib-field", text: name }) : null),
                el("div", { class: "vi-value bib-value" }, control),
                onRemove ? el("button", { type: "button", class: "icon-btn bib-remove", title: t("Remove this field"), "aria-label": t("Remove this field"), onclick: onRemove }, iconEl("x")) : el("span", { class: "bib-remove" }));
        }

        function drawForm() {
            form.replaceChildren();
            const e = chosen;
            if (!e) { form.append(el("p", { class: "bib-empty", text: t("Pick a source on the left, or add one.") })); return; }
            const types = Object.keys(BIB_TYPES).concat(BIB_TYPES[e.type] ? [] : [e.type]);
            const type = el("select", { class: "bib-type", disabled: readOnly, "aria-label": t("Type") }, types.map((k) => el("option", { value: k, text: TYPE_LABELS[k] ? t(TYPE_LABELS[k]) : k, selected: k === e.type })));
            type.addEventListener("change", () => { e.type = type.value; touch(e); drawForm(); });
            const key = el("input", { class: "bib-key", value: e.key, readonly: readOnly, spellcheck: "false", "aria-label": t("Key") });
            key.value = e.key;
            key.addEventListener("input", () => { e.key = key.value.replace(/[\s,{}]/g, ""); touch(e); });
            const rows = [row(t("Type"), type), row(t("Key"), key)];
            const usual = BIB_TYPES[e.type] || [];
            usual.forEach((name) => { if (!e.fields.some((f) => f.name === name)) e.fields.push({ name, value: "", raw: "", bare: false, was: "", empty: true }); });
            e.fields.forEach((f) => {
                const long = LONG_FIELDS.includes(f.name) || String(f.value).length > 90;
                const input = el(long ? "textarea" : "input", { class: "bib-input", readonly: readOnly, rows: long ? 3 : null, "aria-label": f.name });
                input.value = f.value;
                input.addEventListener("input", () => { f.value = input.value; touch(e); });
                const drop = readOnly ? null : () => { e.fields.splice(e.fields.indexOf(f), 1); touch(e); drawForm(); };
                if (!f.named) { rows.push(row(f.name, input, drop)); return; }
                // A field of the person's own naming: its name is typed in the label's place.
                const name = el("input", { class: "bib-name", value: f.name, placeholder: t("field"), spellcheck: "false", "aria-label": t("Name of the field") });
                name.value = f.name;
                name.addEventListener("input", () => { f.name = name.value.trim().toLowerCase().replace(/[^\w:.+-]/g, ""); touch(e); });
                const line = row("", input, drop);
                line.firstChild.replaceWith(name);
                rows.push(line);
            });
            form.append(el("div", { class: "vi-rows bib-rows" }, rows));
            if (!readOnly) {
                const offered = usual.concat(MORE_FIELDS).filter((name, n, all) => all.indexOf(name) === n && !e.fields.some((f) => f.name === name));
                const more = el("select", { class: "bib-more", "aria-label": t("Add a field") }, el("option", { value: "", text: t("Add a field…") }),
                    offered.map((name) => el("option", { value: name, text: LABELS[name] ? t(LABELS[name]) + " (" + name + ")" : name })), el("option", { value: "*", text: t("Another field…") }));
                more.addEventListener("change", () => {
                    const name = more.value;
                    if (!name) return;
                    e.fields.push({ name: name === "*" ? "" : name, value: "", raw: "", bare: false, was: "", named: name === "*" });
                    touch(e);
                    drawForm();
                    const last = form.querySelectorAll(name === "*" ? ".bib-name" : ".bib-input");
                    if (last.length) last[last.length - 1].focus();
                });
                form.append(el("div", { class: "bib-actions" }, more,
                    el("button", { type: "button", class: "btn ghost", onclick: () => duplicate(e) }, iconEl("copy"), t("Duplicate")),
                    el("button", { type: "button", class: "btn ghost bib-delete", onclick: () => remove(e) }, iconEl("trash"), t("Delete"))));
            }
        }

        function freeKey(base) {
            const taken = new Set(entries().map((e) => e.key));
            let key = base || "source", n = 1;
            while (taken.has(key)) { n += 1; key = (base || "source") + n; }
            return key;
        }
        function place(entry) {
            const at = chosen ? blocks.findIndex((b) => b.entry === chosen) + 1 : blocks.length;
            blocks.splice(at || blocks.length, 0, { entry });
            chosen = entry;
            query = ""; search.value = "";
            drawList(); drawForm();
        }
        function newSource() {
            place({ type: "book", key: freeKey("source"), fields: [], changed: true, was: {} });
            form.querySelector(".bib-key")?.select();
        }
        function duplicate(e) {
            place({ type: e.type, key: freeKey(e.key), fields: e.fields.filter((f) => f.value !== "").map((f) => ({ ...f })), changed: true, was: {} });
        }
        function remove(e) {
            const at = blocks.findIndex((b) => b.entry === e);
            blocks.splice(at, 1);
            const left = entries();
            chosen = left[Math.min(Math.max(0, at - 1), left.length - 1)] || null;
            drawList(); drawForm();
            toast(t("%(key)s deleted; it is gone when you save", { key: e.key }));
        }
        search.addEventListener("input", () => { query = search.value; drawList(); });
        drawList();
        drawForm();
    }

    function wireAll() {
        document.querySelectorAll("[data-table-editor]").forEach(wireTable);
        document.querySelectorAll("[data-bib-editor]").forEach(wireBib);
    }
    document.addEventListener("cc-modal-content", wireAll);
    wireAll();
})(typeof window !== "undefined" ? window : globalThis);
