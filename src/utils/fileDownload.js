// Download a file from the backend without saving an error as the file.
//
// Opening an API URL hands the response straight to the browser's (or
// Electron's) downloader, which saves whatever comes back. When the backend
// answers with a JSON error, such as a missing template or an inactive
// license, the user gets that error saved as a .json file and no message.
// Fetching first lets the caller show the error instead.

export function filenameFromDisposition(disposition, fallbackName) {
  const text = String(disposition || '')
  const encoded = text.match(/filename\*\s*=\s*(?:UTF-8'')?([^;]+)/i)
  if (encoded) {
    try {
      const name = decodeURIComponent(encoded[1].trim().replace(/^"|"$/g, ''))
      if (name) return name
    } catch {
      // Fall through to the plain filename.
    }
  }
  const plain = text.match(/filename\s*=\s*("([^"]*)"|[^;]+)/i)
  const name = plain ? (plain[2] ?? plain[1]).trim() : ''
  return name || fallbackName
}

export async function downloadErrorMessage(res) {
  const fallback = `The server answered ${res.status}${res.statusText ? ` ${res.statusText}` : ''}.`
  const text = await res.text().catch(() => '')
  if (!text) return fallback
  try {
    const data = JSON.parse(text)
    if (data && typeof data.error === 'string' && data.error.trim()) return data.error.trim()
  } catch {
    // Not JSON: fall back to the status line.
  }
  return fallback
}

// Fetch `url` and save it as a file. Resolves to the saved filename; rejects
// with the backend's error message when the request fails.
export async function downloadFile(url, fallbackName, { fetchImpl = fetch, save = saveBlob } = {}) {
  const res = await fetchImpl(url)
  if (!res.ok) throw new Error(await downloadErrorMessage(res))
  const filename = filenameFromDisposition(res.headers.get('Content-Disposition'), fallbackName)
  save(await res.blob(), filename)
  return filename
}

export function saveBlob(blob, filename) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  // Give the downloader a moment to read the blob before it is released.
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}
