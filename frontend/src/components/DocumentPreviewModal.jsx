import { useEffect, useState } from "react";

export default function DocumentPreviewModal({
  doc,
  blob,
  canDownload = true,
  onClose,
  onDownload,
}) {
  const [objectUrl, setObjectUrl] = useState("");
  const [textContent, setTextContent] = useState("");

  useEffect(() => {
    if (!blob || !doc) {
      return undefined;
    }

    if (doc.mime_type === "text/plain") {
      let active = true;
      blob.text().then((text) => {
        if (active) {
          setTextContent(text);
        }
      });
      return () => {
        active = false;
      };
    }

    const url = URL.createObjectURL(blob);
    setObjectUrl(url);
    return () => {
      URL.revokeObjectURL(url);
      setObjectUrl("");
    };
  }, [blob, doc]);

  if (!doc || !blob) {
    return null;
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="preview-title">
      <div className="modal-panel modal-panel-lg">
        <div className="modal-header">
          <div>
            <h2 id="preview-title" className="modal-title">
              {doc.title}
            </h2>
            <span className="muted-text small-text">{doc.original_filename}</span>
          </div>
          <div className="modal-actions">
            {canDownload && (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => onDownload(doc)}
              >
                Download
              </button>
            )}
            <button type="button" className="btn btn-secondary btn-sm" onClick={onClose}>
              Close
            </button>
          </div>
        </div>

        <div className="modal-body preview-body">
          {doc.mime_type === "text/plain" && (
            <pre className="text-preview">{textContent}</pre>
          )}
          {doc.mime_type === "application/pdf" && objectUrl && (
            <iframe
              title={doc.title}
              src={objectUrl}
              className="pdf-preview"
            />
          )}
          {(doc.mime_type === "image/png" || doc.mime_type === "image/jpeg") && objectUrl && (
            <img src={objectUrl} alt={doc.title} className="image-preview" />
          )}
        </div>
      </div>
    </div>
  );
}
