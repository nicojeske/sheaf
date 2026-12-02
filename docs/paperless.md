# Paperless-ngx

![The upload queue](screenshots/upload-queue.png)

## Setting it up

Open **☰ → Paperless settings…** and enter the base URL (for example
`https://paperless.example.com`) and an API token, then press **Test
connection**.

The token is stored in your **keyring** via the Secret Service (libsecret). If
no keyring is available, it falls back to `~/.config/scanner/token` with `0600`
permissions, and the settings dialog says so instead of downgrading silently.
The token is never written to `config.toml` and never logged.

## Sending documents

**Send to Paperless** queues the selection as one document, with nothing but the
PDF (no title or tags), and returns immediately. The next receipt can go
straight into the feeder without waiting. Uploading and consumption happen in
the background.

As soon as anything is queued, an upload-queue button appears in the header bar
("2 uploading", turning red on a failure). Its popover lists every document with
its state. Send several receipts back to back and they upload and get consumed
independently; nothing waits on Paperless' own processing time.

Paperless answers an upload with a task UUID, not a finished document.
Consumption happens afterwards and can still fail, most often because a
rescanned receipt is rejected as a duplicate. The popover shows the real result
("Consumed as document #123") or the real reason for failure. Its **Retry**
reuses the PDF that was already built instead of exporting it again. A failure
never stops the rest of the queue.

Uploaded pages stay in the grid, dimmed and labelled with their document id, so
the whole session's history is visible. **Clear uploaded pages** (in the Send
button's menu) removes them once you are done. Selecting nothing sends every
page not already queued or uploaded, so pressing Send again after a batch only
picks up what is new.

For the occasional document that needs a title, a date, a correspondent or tags
set by hand, the Send button's menu also has **Send with details…**. The form
fetches tags, correspondents and document types from the server, and its upload
goes through the same background queue, so it does not block the window either.

## Compression

![Paperless settings](screenshots/paperless-settings.png)

The uploaded PDF is **compressed** by default. Gray and colour pages are
downsampled to 200 dpi and stored as JPEG at quality 75. That turns a typical
4–5 MB single page into about 0.5 MB, with text still sharp enough to OCR.
Lineart pages are left as they are, since they are already small.

This exists for setups where Paperless passes documents on to a service with a
file size limit. **Paperless settings → Upload compression** turns it off or
changes the quality and resolution. **Save as PDF** is unaffected and always
lossless.

## Failures and closing the window

On failure, the local PDF is kept (under `~/.cache/scanner/`) until a retry
succeeds, so nothing is lost.

If uploads are still running when you close the window, Sheaf asks first.
Waiting lets them finish: deleting the scan's temporary files while an export
is still reading them would corrupt it.

OCR is not performed locally. Paperless-ngx runs it on the server during
consumption.
