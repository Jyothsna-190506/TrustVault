import { useRef, useState } from "react";
import { uploadDocument } from "../api/documents";
import { extractApiError, formatBytes } from "../utils/formatters";
import { SecurityLockBanner } from "./VaultIllustrations";

const MAX_SIZE_BYTES = 25 * 1024 * 1024;
const ALLOWED_EXTENSIONS = [".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg"];

function validateFileClientSide(file) {
  if (!file) return "Please choose a file to upload.";
  if (file.size === 0) return "Empty files cannot be uploaded.";
  if (file.size > MAX_SIZE_BYTES) {
    return "File exceeds the 25 MB maximum upload limit.";
  }
  const lowerName = file.name.toLowerCase();
  const hasAllowedExt = ALLOWED_EXTENSIONS.some((ext) => lowerName.endsWith(ext));
  if (!hasAllowedExt) {
    return "Unsupported file format. Allowed: PDF, DOCX, TXT, PNG, JPG, JPEG.";
  }
  return "";
}

export default function UploadDocumentModal({ open, onClose, onUploaded }) {
  const fileInputRef = useRef(null);
  const [selectedFile, setSelectedFile] = useState(null);
  const [title, setTitle] = useState("");
  const [dragActive, setDragActive] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [error, setError] = useState("");
  const [uploadedDoc, setUploadedDoc] = useState(null);

  if (!open) {
    return null;
  }

  function resetForm() {
    setSelectedFile(null);
    setTitle("");
    setUploadProgress(0);
    setError("");
    setUploadedDoc(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  }

  function handleClose() {
    if (uploading) return;
    resetForm();
    onClose();
  }

  function handleFileSelection(file) {
    setError("");
    setUploadedDoc(null);
    if (!file) {
      setSelectedFile(null);
      return;
    }
    const validationError = validateFileClientSide(file);
    if (validationError) {
      setSelectedFile(null);
      setError(validationError);
      return;
    }
    setSelectedFile(file);
    if (!title.trim()) {
      setTitle(file.name);
    }
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setUploadedDoc(null);

    const validationError = validateFileClientSide(selectedFile);
    if (validationError) {
      setError(validationError);
      return;
    }

    setUploading(true);
    setUploadProgress(0);
    try {
      const created = await uploadDocument({
        file: selectedFile,
        title,
        onProgress: setUploadProgress,
      });
      setUploadedDoc(created);
      setSelectedFile(null);
      setTitle("");
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
      onUploaded?.(created);
    } catch (err) {
      setError(extractApiError(err, "Upload failed. Please check the file and try again."));
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="upload-modal-title">
      <div className="modal-panel modal-panel-md">
        <div className="modal-header">
          <div>
            <h2 id="upload-modal-title" className="modal-title">
              Upload to Vaultora
            </h2>
            <span className="muted-text small-text">
              Files are SHA-256 verified and stored in private Supabase Storage.
            </span>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={handleClose} disabled={uploading}>
            Close
          </button>
        </div>

        {uploadedDoc && (
          <SecurityLockBanner
            message={`"${uploadedDoc.title}" validated and locked in your private Vaultora vault.`}
          />
        )}

        {error && (
          <div className="alert alert-error" role="alert">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="form-stack">
          <div
            className={`dropzone ${dragActive ? "dropzone-active" : ""} ${
              uploading ? "dropzone-uploading" : ""
            }`}
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={(e) => {
              e.preventDefault();
              setDragActive(false);
            }}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              const file = e.dataTransfer?.files?.[0];
              if (file) handleFileSelection(file);
            }}
            onClick={() => !uploading && fileInputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if ((e.key === "Enter" || e.key === " ") && !uploading) {
                e.preventDefault();
                fileInputRef.current?.click();
              }
            }}
          >
            <input
              ref={fileInputRef}
              type="file"
              className="sr-only"
              accept=".pdf,.docx,.txt,.png,.jpg,.jpeg"
              onChange={(e) => handleFileSelection(e.target.files?.[0] || null)}
              disabled={uploading}
            />

            <div className="vault-entry-doc" style={{ marginBottom: "0.65rem" }} aria-hidden="true">
              {uploadedDoc ? (
                <svg width="42" height="42" viewBox="0 0 24 24" fill="none" stroke="#2e5c42" strokeWidth="2.2">
                  <circle cx="12" cy="12" r="10" />
                  <path d="M8 12.5l2.8 2.8L16.5 9.5" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              ) : (
                <svg width="42" height="42" viewBox="0 0 24 24" fill="none" stroke="#B37049" strokeWidth="1.9">
                  <path d="M14 2H7a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V7z" />
                  <path d="M14 2v5h5" />
                  <path d="M12 18v-6M9.5 14.5L12 12l2.5 2.5" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              )}
            </div>

            {selectedFile ? (
              <div>
                <strong>{selectedFile.name}</strong>
                <p className="muted-text small-text" style={{ marginTop: "0.25rem" }}>
                  {formatBytes(selectedFile.size)} — Click or drop another file to replace
                </p>
              </div>
            ) : (
              <div>
                <strong>Drag and drop your file into the vault, or click to browse</strong>
                <p className="muted-text small-text" style={{ marginTop: "0.25rem" }}>
                  PDF, DOCX, TXT, PNG, JPG/JPEG • Maximum 25 MB
                </p>
              </div>
            )}
          </div>

          <div className="form-field">
            <label htmlFor="modal-doc-title">Document title (optional)</label>
            <input
              id="modal-doc-title"
              type="text"
              maxLength={255}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Defaults to sanitized filename"
              disabled={uploading}
            />
          </div>

          {uploading && (
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "0.35rem" }}>
                <span className="small-text muted-text">Securing and uploading to private vault...</span>
                <strong className="small-text">{uploadProgress}%</strong>
              </div>
              <div className="progress-track" aria-label="Upload progress">
                <div className="progress-fill" style={{ width: `${uploadProgress}%` }} />
              </div>
            </div>
          )}

          <div className="modal-actions modal-actions-end" style={{ marginTop: "0.5rem" }}>
            <button type="button" className="btn btn-secondary btn-sm" onClick={handleClose} disabled={uploading}>
              {uploadedDoc ? "Done" : "Cancel"}
            </button>
            <button type="submit" className="btn btn-primary btn-sm" disabled={uploading || !selectedFile}>
              {uploading ? `Uploading (${uploadProgress}%)` : "Upload Document"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
