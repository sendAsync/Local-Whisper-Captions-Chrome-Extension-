# Plan: Add Transcript Persistence and Download to Local Whisper Captions

## Context

This is a Chrome Extension (Manifest V3) that runs OpenAI's Whisper model entirely in-browser via Hugging Face Transformers.js + ONNX Runtime Web. There is no backend server. The extension currently:
- Captures tab audio via `chrome.tabCapture`
- Runs Whisper inference locally (WebGPU/WASM)
- Displays captions in a floating overlay via `content.js`
- Has no transcript persistence or download capability

**Goal:** Persist all caption transcripts to `chrome.storage.local` and add a Download button to the popup that exports them as a `.txt` file with timestamps.

---

## Data Model

```js
// Each entry stored in chrome.storage.local under key 'transcriptEntries'
{
  sessionId: string,  // UUID created at START_CAPTIONING; groups entries per session
  seq: number,        // monotonic integer per session
  ts: number,         // Date.now() of capture
  text: string        // non-empty, deduplicated Whisper output
}
```

- Cap: `MAX_TRANSCRIPT_ENTRIES = 5000` — oldest 100 evicted when exceeded
- Periodic flush: every 500 new entries + on `stopCaptioning`
- No `downloads` permission needed — uses Blob + programmatic anchor click

---

## Export Formats

**`.txt`** — `[HH:MM:SS] Your caption text here` (one line per entry, line-separated)

**`.srt`** — Standard subtitle format:
```
1
00:00:00,000 --> 00:00:03,000
Your caption text here

2
00:00:03,500 --> 00:00:06,500
Next caption text here
```

- Entry `i` end time = entry `i+1` start time (or `start + 3s` for the last entry)
- Duration between entries uses the actual timestamp delta from storage

The popup Download button will offer both formats via a `<select>` dropdown inside the transcript panel.

---

## Changes

### 1. `src/background.js`

**Add constants near top (after existing constants):**
```js
const TRANSCRIPT_STORAGE_KEY = 'transcriptEntries';
const MAX_TRANSCRIPT_ENTRIES = 5000;
```

**Extend `captionState` init (add three fields):**
```js
transcriptEntries: [],   // in-memory accumulator
sessionId: null,         // set on START_CAPTIONING
transcriptSeq: 0,        // reset per session
```

**In `startCaptioning()` — assign sessionId when capture starts:**
```js
sessionId: crypto.randomUUID(),
transcriptSeq: 0,
transcriptEntries: [],   // fresh per session (or keep accumulating across sessions)
```

**In `OFFSCREEN_TRANSCRIPT` handler — intercept and store (inside existing `running` guard):**
- Guard against duplicate text (check against previous entry's `text`)
- Push entry with `sessionId`, `seq`, `ts`, `text`
- Evict oldest 100 if over cap
- Flush to `chrome.storage.local` every 500 entries

**In `stopCaptioning()` — flush to storage:**
```js
await chrome.storage.local.set({ [TRANSCRIPT_STORAGE_KEY]: captionState.transcriptEntries });
```

**Add two new message handlers:**
```js
// GET_TRANSCRIPT_ENTRIES — returns all stored entries
// CLEAR_TRANSCRIPT — empties in-memory array and storage
```

**On `chrome.runtime.onStartup` — hydrate from storage**

---

### 2. `src/popup.html`

Add transcript panel after the `installed-panel` section (line 100), before `<p id="status">`:

```html
<section class="transcript-panel">
  <div class="transcript-header">
    <span id="transcript-count">0 lines</span>
    <div class="transcript-actions">
      <select id="export-format" class="export-format-select">
        <option value="txt">.txt</option>
        <option value="srt">.srt</option>
      </select>
      <button id="download-transcript" class="secondary transcript-btn" type="button" disabled>Download</button>
      <button id="clear-transcript" class="secondary transcript-btn" type="button" disabled>Clear</button>
    </div>
  </div>
</section>
```

---

### 3. `src/popup.css`

Add after `.installed-panel`:
```css
.transcript-panel { ... }
.transcript-header { display: flex; justify-content: space-between; align-items: center; }
.transcript-actions { display: flex; gap: 6px; align-items: center; }
.export-format-select { width: auto; padding: 4px 6px; font-size: 11px; border-radius: 6px; }
.transcript-btn { width: auto; padding: 5px 10px; font-size: 11px; }
button#download-transcript { background: #1a7f37; }  /* green */
```

---

### 4. `src/popup.js`

**Declare new elements:**
```js
const transcriptCountEl = document.getElementById('transcript-count');
const downloadTranscriptBtn = document.getElementById('download-transcript');
const clearTranscriptBtn = document.getElementById('clear-transcript');
```

**Add functions:**
- `formatTimestampSRT(ts)` — converts `Date.now()` to `HH:MM:SS,mmm` SRT format
- `formatTranscriptTXT(entries)` — maps entries to `[HH:MM:SS] text` lines, joined by `\n`
- `formatTranscriptSRT(entries)` — maps entries to SRT format (seq, start-->end, text with blank line separator)
- `buildDownloadFilename(format)` — returns `captions-YYYY-MM-DD-HH-MM-SS.{format}`
- `downloadTranscript(entries, format)` — Blob + anchor click; no permissions needed
- `clearTranscript()` — sends `CLEAR_TRANSCRIPT` to background
- `updateTranscriptUI(entries)` — updates count label and button disabled states

**Wire event listeners:**
- `downloadTranscriptBtn.click` → read selected format → fetch entries → download
- `clearTranscriptBtn.click` → clear → update UI

**Call `updateTranscriptUI` from `render()`** on every poll cycle.

---

## Files Modified

| File | Changes |
|---|---|
| `src/background.js` | Transcript storage logic, new message handlers |
| `src/popup.html` | Transcript panel markup |
| `src/popup.css` | Transcript panel styles |
| `src/popup.js` | Download/clear logic, UI update |

---

## Verification

1. **.txt download:** Load model → Start → speak → Stop → select `.txt` → Download → file saved with `[HH:MM:SS] text` lines
2. **.srt download:** Same flow → select `.srt` → Download → valid SRT file with sequential numbers and `HH:MM:SS,mmm` timestamps
3. **Persistence:** Restart browser → reopen popup → Download still enabled with correct line count
4. **Clear:** Click "Clear" → count resets to 0, both buttons disabled, storage is empty
5. **Long session (>5000 entries):** Oldest 100 entries evicted, periodic flushes complete without errors
