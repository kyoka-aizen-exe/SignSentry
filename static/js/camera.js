/**
 * SignSentry Camera & File Upload Handler
 * Uses getUserMedia with rear-facing (environment) preference on mobile,
 * with graceful fallback to standard file upload if camera is unavailable or denied.
 */
class SignCameraCapture {
  constructor(opts) {
    this.video = document.getElementById(opts.videoId);
    this.canvas = document.getElementById(opts.canvasId);
    this.previewImg = document.getElementById(opts.previewId);
    this.placeholder = document.getElementById(opts.placeholderId);
    this.fileInput = document.getElementById(opts.fileInputId);
    this.openCamBtn = document.getElementById(opts.openCamBtnId);
    this.captureBtn = document.getElementById(opts.captureBtnId);
    this.retakeBtn = document.getElementById(opts.retakeBtnId);
    this.statusEl = document.getElementById(opts.statusId);
    this.submitBtn = document.getElementById(opts.submitBtnId);
    this.dropZone = this.video ? this.video.closest(".camera-box") : null;

    this.stream = null;
    this.capturedBlob = null;

    this._bindEvents();
  }

  _setStatus(msg, isError = false) {
    if (!this.statusEl) return;
    this.statusEl.textContent = msg;
    this.statusEl.style.color = isError ? "#FCA5A5" : "#94A3B8";
  }

  _bindEvents() {
    if (this.openCamBtn) {
      this.openCamBtn.addEventListener("click", () => this.startCamera());
    }
    if (this.captureBtn) {
      this.captureBtn.addEventListener("click", () => this.capturePhoto());
    }
    if (this.retakeBtn) {
      this.retakeBtn.addEventListener("click", () => this.retake());
    }
    if (this.fileInput) {
      this.fileInput.addEventListener("change", (e) => this.handleFileSelect(e));
    }

    // Accept images dragged from File Explorer, WhatsApp, or another browser tab.
    if (this.dropZone) {
      this.dropZone.addEventListener("dragenter", (e) => this._onDragOver(e));
      this.dropZone.addEventListener("dragover", (e) => this._onDragOver(e));
      this.dropZone.addEventListener("dragleave", (e) => this._onDragLeave(e));
      this.dropZone.addEventListener("drop", (e) => this._onDrop(e));
      this.dropZone.style.cursor = "copy";
      this.dropZone.setAttribute("aria-label", "Drop an image here to upload it");
      this.dropZone.setAttribute("tabindex", "0");
      this.dropZone.addEventListener("keydown", (e) => {
        if ((e.key === "Enter" || e.key === " ") && this.fileInput) {
          e.preventDefault();
          this.fileInput.click();
        }
      });
    }
  }

  _onDragOver(event) {
    event.preventDefault();
    event.stopPropagation();
    if (event.dataTransfer) event.dataTransfer.dropEffect = "copy";
    if (this.dropZone) {
      this.dropZone.style.outline = "2px dashed var(--accent, #14b8a6)";
      this.dropZone.style.outlineOffset = "-6px";
      this.dropZone.style.backgroundColor = "rgba(20, 184, 166, 0.10)";
    }
  }

  _onDragLeave(event) {
    event.preventDefault();
    if (event.relatedTarget && this.dropZone && this.dropZone.contains(event.relatedTarget)) return;
    this._clearDropHighlight();
  }

  _clearDropHighlight() {
    if (!this.dropZone) return;
    this.dropZone.style.outline = "";
    this.dropZone.style.outlineOffset = "";
    this.dropZone.style.backgroundColor = "";
  }

  _onDrop(event) {
    event.preventDefault();
    event.stopPropagation();
    this._clearDropHighlight();
    const files = event.dataTransfer && event.dataTransfer.files;
    if (!files || !files.length) {
      this._setStatus("Drop an image file here. Drag the actual photo, not its message link.", true);
      return;
    }
    this._useFile(files[0]);
  }

  async startCamera() {
    // Browsers only expose the live camera API on secure origins (HTTPS or localhost).
    // A phone opening the laptop's private Wi-Fi IP over HTTP should use the camera
    // file picker instead; the file input has capture="environment" in the templates.
    if (window.isSecureContext === false) {
      this._setStatus(
        "Live camera preview needs HTTPS. On this phone, tap Upload Image and choose Take Photo to use the rear camera.",
        true
      );
      return;
    }

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      this._setStatus(
        "Live camera preview is unavailable in this browser. Tap Upload Image and take or choose a photo instead.",
        true
      );
      return;
    }

    try {
      this.stopCamera();
      this.stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: { ideal: "environment" },
          width: { ideal: 1280 },
          height: { ideal: 960 },
        },
        audio: false,
      });

      this.video.srcObject = this.stream;
      this.video.style.display = "block";
      if (this.previewImg) this.previewImg.style.display = "none";
      if (this.placeholder) this.placeholder.style.display = "none";

      this.capturedBlob = null;
      if (this.captureBtn) this.captureBtn.style.display = "inline-flex";
      if (this.retakeBtn) this.retakeBtn.style.display = "none";
      if (this.submitBtn) this.submitBtn.disabled = true;

      this._setStatus("Camera active. Frame the entire payment sign clearly and press Capture.");
    } catch (err) {
      this._setStatus(
        "Camera permission denied or unavailable. You can still upload a photograph from your device.",
        true
      );
    }
  }

  stopCamera() {
    if (this.stream) {
      this.stream.getTracks().forEach((t) => t.stop());
      this.stream = null;
    }
    if (this.video) {
      this.video.srcObject = null;
      this.video.style.display = "none";
    }
  }

  capturePhoto() {
    if (!this.video || !this.video.videoWidth) return;
    this.canvas.width = this.video.videoWidth;
    this.canvas.height = this.video.videoHeight;
    const ctx = this.canvas.getContext("2d");
    ctx.drawImage(this.video, 0, 0, this.canvas.width, this.canvas.height);

    this.canvas.toBlob(
      (blob) => {
        if (!blob) return;
        this.capturedBlob = blob;
        const url = URL.createObjectURL(blob);
        this.previewImg.src = url;
        this.previewImg.style.display = "block";
        this.stopCamera();

        if (this.captureBtn) this.captureBtn.style.display = "none";
        if (this.retakeBtn) this.retakeBtn.style.display = "inline-flex";
        if (this.submitBtn) this.submitBtn.disabled = false;
        this._setStatus("Photograph captured. Review the preview and submit when ready.");

        // Sync captured blob into fileInput via DataTransfer so standard form posts also work
        if (this.fileInput && typeof DataTransfer !== "undefined") {
          const dt = new DataTransfer();
          dt.items.add(new File([blob], "camera_capture.jpg", { type: "image/jpeg" }));
          this.fileInput.files = dt.files;
        }
      },
      "image/jpeg",
      0.92
    );
  }

  retake() {
    this.capturedBlob = null;
    if (this.fileInput) this.fileInput.value = "";
    this.startCamera();
  }

  handleFileSelect(event) {
    const file = event.target.files && event.target.files[0];
    if (!file) return;
    this._useFile(file);
  }

  _useFile(file) {
    if (!file.type || !["image/png", "image/jpeg", "image/webp"].includes(file.type)) {
      this._setStatus("Please choose a PNG, JPG/JPEG, or WEBP image file.", true);
      if (this.fileInput) this.fileInput.value = "";
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      this._setStatus("This image is larger than 10 MB. Choose a smaller image.", true);
      if (this.fileInput) this.fileInput.value = "";
      return;
    }
    this.stopCamera();
    this.capturedBlob = file;

    // Assign dropped files to the form input so both registration and verification submit them.
    if (this.fileInput && typeof DataTransfer !== "undefined") {
      const dt = new DataTransfer();
      dt.items.add(file);
      this.fileInput.files = dt.files;
    }

    const url = URL.createObjectURL(file);
    this.previewImg.src = url;
    this.previewImg.style.display = "block";
    if (this.placeholder) this.placeholder.style.display = "none";
    if (this.captureBtn) this.captureBtn.style.display = "none";
    if (this.retakeBtn) this.retakeBtn.style.display = "none";
    if (this.submitBtn) this.submitBtn.disabled = false;
    this._setStatus(`Selected file: ${file.name}`);
  }

  getImageFile() {
    if (this.capturedBlob) {
      if (this.capturedBlob instanceof File) return this.capturedBlob;
      return new File([this.capturedBlob], "camera_capture.jpg", { type: "image/jpeg" });
    }
    if (this.fileInput && this.fileInput.files && this.fileInput.files[0]) {
      return this.fileInput.files[0];
    }
    return null;
  }
}
