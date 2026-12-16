import { useState } from 'react'

// Help screenshots are captured separately from the code, so a section can be
// written and shipped before its images exist. Rather than render a broken
// image icon and a caption describing something the reader cannot see, hide
// the whole figure when the file is missing. Dropping the PNG into
// public/help-screenshots/ is all that is needed to make it appear.
export function HelpScreenshot({ src, alt, caption }) {
  const [failed, setFailed] = useState(false)
  if (failed) return null
  return (
    <div style={{ marginBottom: '1.5rem' }}>
      <img
        src={src}
        alt={alt}
        onError={() => setFailed(true)}
        style={{
          maxWidth: '100%',
          height: 'auto',
          borderRadius: '4px',
          border: '1px solid var(--p-333)',
        }}
      />
      {caption && (
        <p style={{ margin: '0.45rem 0 0', color: 'var(--text-muted)', fontSize: '0.82rem' }}>
          {caption}
        </p>
      )}
    </div>
  )
}
