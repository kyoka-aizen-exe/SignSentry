/**
 * SignSentry camera, QR-preview, and image-upload controller.
 *
 * Browser QR detection is a convenience only. The complete photograph is
 * always submitted so the server can run the authoritative QR and visual
 * tamper checks against the stored reference image.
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
    this.takePhotoBtn = document.getElementById(opts.takePhotoBtnId);
    this.galleryBtn = document.getElementById(opts.galleryBtnId);
    this.scanQrBtn = document.getElementById(opts.scanQrBtnId);
    this.statusEl = document.getElementById(opts.statusId);
    this.qrStatusEl = document.getElementById(opts.qrStatusId);
    this.submitBtn = document.getElementById(opts.submitBtnId);
    this.signSelect = opts.signSelectId ? document.getElementById(opts.signSelectId) : null;
    this.qrResolveUrl = opts.qrResolveUrl || null;
    this.qrImageResolveUrl = opts.qrImageResolveUrl || null;
    this.csrfToken = opts.csrfToken || null;
    this.dropZone = this.video ? this.video.closest(".camera-box") : null;

    this.stream = null;
    this.capturedBlob = null;
    this.previewUrl = null;
    this.barcodeDetector = null;
    this.scanTimer = null;
    this.scanActive = false;
    this.detectedQrCount = 0;
    this.qrMatchingMode = false;
    this.lastQrPayload = "";
    this.lastQrResolvedAt = 0;
    this.qrResolveInProgress = false;

    this._bindEvents();
    window.addEventListener("pagehide", () => this.stopCamera(), { once: true });
  }

  _setStatus(message, isError = false) {
    if (!this.statusEl) return;
    this.statusEl.textContent = message;
    this.statusEl.style.color = isError ? "#FCA5A5" : "#94A3B8";
  }

  _setQrStatus(message, state = "info") {
    if (!this.qrStatusEl) return;
    this.qrStatusEl.textContent = message;
    this.qrStatusEl.dataset.state = state;
    const statusClasses = ["alert-success", "alert-info", "alert-warning", "alert-danger"];
    this.qrStatusEl.classList.remove(...statusClasses);
    const classForState = {
      success: "alert-success",
      warning: "alert-warning",
      error: "alert-danger",
      info: "alert-info",
    };
    this.qrStatusEl.classList.add(classForState[state] || "alert-info");
    this.qrStatusEl.setAttribute("aria-live", "polite");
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
    if (this.takePhotoBtn) {
      this.takePhotoBtn.addEventListener("click", () => this._openNativePicker(true));
    }
    if (this.galleryBtn) {
      this.galleryBtn.addEventListener("click", () => this._openNativePicker(false));
    }
    if (this.scanQrBtn) {
      this.scanQrBtn.addEventListener("click", () => this.startQrScanner());
    }
    if (this.fileInput) {
      this.fileInput.addEventListener("change", (event) => this.handleFileSelect(event));
    }

    // Accept images dragged from File Explorer, WhatsApp, or another browser tab.
    if (this.dropZone) {
      this.dropZone.addEventListener("dragenter", (event) => this._onDragOver(event));
      this.dropZone.addEventListener("dragover", (event) => this._onDragOver(event));
      this.dropZone.addEventListener("dragleave", (event) => this._onDragLeave(event));
      this.dropZone.addEventListener("drop", (event) => this._onDrop(event));
      this.dropZone.style.cursor = "copy";
      this.dropZone.setAttribute("aria-label", "Drop an image here to upload it");
      this.dropZone.setAttribute("tabindex", "0");
      this.dropZone.addEventListener("keydown", (event) => {
        if ((event.key === "Enter" || event.key === " ") && this.galleryBtn) {
          event.preventDefault();
          this.galleryBtn.click();
        }
      });
    }
  }

  _openNativePicker(useCamera) {
    if (!this.fileInput) return;
    // One named input is shared by both actions, so only one image is posted.
    // The capture attribute is a browser hint; browser UI can vary by device.
    if (useCamera) {
      this.fileInput.setAttribute("capture", "environment");
    } else {
      this.fileInput.removeAttribute("capture");
    }
    this.fileInput.click();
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
    this._useFile(files[0], true);
  }

  async startCamera() {
    // Live camera access requires HTTPS or localhost. Native camera capture and
    // gallery selection remain available over a private-network HTTP address.
    if (window.isSecureContext === false) {
      this._setStatus("Live camera preview needs HTTPS. Use Take Photo to open your phone camera, or choose an image from the gallery.", true);
      this._setQrStatus("Live preview is blocked on this non-HTTPS address. The photo upload options still work.", "warning");
      return;
    }

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      this._setStatus("Live camera preview is unavailable in this browser. Use Take Photo or Choose from Gallery instead.", true);
      this._setQrStatus("This browser does not provide live camera access. Photo upload is still available.", "warning");
      return;
    }

    try {
      this.stopCamera();
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: { ideal: "environment" },
          width: { ideal: 1280 },
          height: { ideal: 960 },
        },
        audio: false,
      });

      this.stream = stream;
      this.video.srcObject = stream;
      this.video.style.display = "block";
      if (this.previewImg) this.previewImg.style.display = "none";
      if (this.placeholder) this.placeholder.style.display = "none";
      this._revokePreviewUrl();

      this.capturedBlob = null;
      this.detectedQrCount = 0;
      if (this.fileInput) this.fileInput.value = "";
      if (this.captureBtn) this.captureBtn.style.display = "inline-flex";
      if (this.retakeBtn) this.retakeBtn.style.display = "none";
      if (this.submitBtn) this.submitBtn.disabled = true;

      await this.video.play();
      this._setStatus("Camera active. Keep the complete payment sign in frame, then capture the full photo.");
      await this._startQrDetection();
    } catch (error) {
      this.stopCamera();
      this._setStatus("Camera permission was denied or the camera is unavailable. You can still take or upload a photo.", true);
      this._setQrStatus("Could not start live QR preview. Use Take Photo or Choose from Gallery instead.", "warning");
    }
  }

  startQrScanner() {
    this.qrMatchingMode = true;
    this.lastQrPayload = "";
    this.lastQrResolvedAt = 0;
    this.startCamera();
  }

  async _startQrDetection() {
    this._stopQrDetection();
    if (typeof window.BarcodeDetector !== "function") {
      this._setQrStatus("Camera is ready. Automatic on-screen QR detection is not supported here; capture the full sign and SignSentry will decode it on the server.", "warning");
      if (this.qrMatchingMode) this._startQrImageDetection();
      return;
    }

    try {
      if (typeof window.BarcodeDetector.getSupportedFormats === "function") {
        const formats = await window.BarcodeDetector.getSupportedFormats();
        if (!formats.includes("qr_code")) {
          this._setQrStatus("This browser cannot preview QR codes live. Capture the full sign; the server will decode it.", "warning");
          return;
        }
      }

      this.barcodeDetector = new window.BarcodeDetector({ formats: ["qr_code"] });
      this.scanActive = true;
      this._setQrStatus("Looking for a QR code… Keep the entire sign visible in the frame.", "info");

      const scanFrame = async () => {
        if (!this.scanActive || !this.stream) return;
        if (!this.video || this.video.readyState < 2) {
          this.scanTimer = window.setTimeout(scanFrame, 300);
          return;
        }

        try {
          // Do not display or log the raw QR value; it may contain payment details.
          const detections = await this.barcodeDetector.detect(this.video);
          this.detectedQrCount = detections.length;
          if (detections.length === 1) {
            this._setQrStatus("QR code detected. Keep the QR, logo, and full sticker visible, then capture the complete sign.", "success");
            if (this.qrMatchingMode) await this._resolveQrPayload(detections[0].rawValue || "");
          } else if (detections.length > 1) {
            this._setQrStatus(`${detections.length} QR codes detected. Capture the full sign; you can choose the correct code if prompted.`, "success");
          } else {
            this._setQrStatus("Looking for a QR code… Move closer, reduce glare, and keep the code in focus.", "info");
          }
        } catch (error) {
          this._stopQrDetection();
          this._setQrStatus("Live QR preview is unavailable. Capture the full sign; SignSentry will decode it on the server.", "warning");
          return;
        }

        if (this.scanActive) this.scanTimer = window.setTimeout(scanFrame, 300);
      };

      scanFrame();
    } catch (error) {
      this._stopQrDetection();
      this._setQrStatus("Live QR preview could not start. Capture the full sign; SignSentry will decode it on the server.", "warning");
    }
  }

  async _resolveQrPayload(payload) {
    const cleanPayload = (payload || "").trim();
    if (!cleanPayload || !this.qrResolveUrl || this.qrResolveInProgress) return;
    const now = Date.now();
    if (cleanPayload === this.lastQrPayload && now - this.lastQrResolvedAt < 2500) return;
    this.lastQrPayload = cleanPayload;
    this.lastQrResolvedAt = now;
    this.qrResolveInProgress = true;

    const formData = new FormData();
    formData.set("payload", cleanPayload);
    if (this.csrfToken) formData.set("csrf_token", this.csrfToken);

    try {
      const response = await fetch(this.qrResolveUrl, {
        method: "POST",
        body: formData,
      });
      const data = await response.json();
      if (response.ok) {
        if (this.signSelect) this.signSelect.value = String(data.sign_id);
        this.qrMatchingMode = false;
        this._setQrStatus(`QR matched: ${data.sign_name}. Capturing the full sign...`, "success");
        this.capturePhoto();
        return;
      }
      this._setQrStatus(data.error || "This QR code is not registered.", "error");
    } catch (error) {
      this._setQrStatus("Could not verify the scanned QR code. Try again.", "error");
    } finally {
      this.qrResolveInProgress = false;
    }
  }

  _startQrImageDetection() {
    if (!this.qrImageResolveUrl || !this.stream) return;
    this.scanActive = true;
    this._setQrStatus("Looking for a registered QR code on the server… Hold the code steady.", "info");

    const scanFrame = async () => {
      if (!this.scanActive || !this.stream || !this.video || this.video.readyState < 2) {
        if (this.scanActive) this.scanTimer = window.setTimeout(scanFrame, 900);
        return;
      }
      this.canvas.width = this.video.videoWidth;
      this.canvas.height = this.video.videoHeight;
      const context = this.canvas.getContext("2d");
      if (!context) return;
      context.drawImage(this.video, 0, 0, this.canvas.width, this.canvas.height);

      const blob = await new Promise((resolve) => this.canvas.toBlob(resolve, "image/jpeg", 0.82));
      if (!blob || !this.scanActive) return;
      const formData = new FormData();
      formData.set("image", blob, "qr-frame.jpg");
      if (this.csrfToken) formData.set("csrf_token", this.csrfToken);

      try {
        const response = await fetch(this.qrImageResolveUrl, {
          method: "POST",
          body: formData,
        });
        const data = await response.json();
        if (response.ok) {
          if (this.signSelect) this.signSelect.value = String(data.sign_id);
          this.qrMatchingMode = false;
          this._setQrStatus(`QR matched: ${data.sign_name}. Capturing the full sign...`, "success");
          this.capturePhoto();
          return;
        }
      } catch (error) {
        // Retry on the next frame.
      }

      if (this.scanActive) this.scanTimer = window.setTimeout(scanFrame, 900);
    };
    scanFrame();
  }

  _stopQrDetection() {
    this.scanActive = false;
    if (this.scanTimer !== null) {
      window.clearTimeout(this.scanTimer);
      this.scanTimer = null;
    }
  }

  stopCamera() {
    this._stopQrDetection();
    if (this.stream) {
      this.stream.getTracks().forEach((track) => track.stop());
      this.stream = null;
    }
    if (this.video) {
      this.video.pause();
      this.video.srcObject = null;
      this.video.style.display = "none";
    }
  }

  _revokePreviewUrl() {
    if (this.previewUrl) {
      URL.revokeObjectURL(this.previewUrl);
      this.previewUrl = null;
    }
  }

  _clearSelectedImage() {
    this.capturedBlob = null;
    if (this.fileInput) this.fileInput.value = "";
    if (this.previewImg) this.previewImg.style.display = "none";
    if (this.placeholder) this.placeholder.style.display = "flex";
    if (this.submitBtn) this.submitBtn.disabled = true;
    this._revokePreviewUrl();
  }

  _showPreview(blob) {
    this._revokePreviewUrl();
    this.previewUrl = URL.createObjectURL(blob);
    if (this.previewImg) {
      this.previewImg.src = this.previewUrl;
      this.previewImg.style.display = "block";
    }
    if (this.placeholder) this.placeholder.style.display = "none";
  }

  capturePhoto() {
    if (!this.video || !this.canvas || !this.video.videoWidth || !this.video.videoHeight) {
      this._setStatus("The camera is not ready yet. Wait for the preview, then capture again.", true);
      return;
    }

    this.canvas.width = this.video.videoWidth;
    this.canvas.height = this.video.videoHeight;
    const context = this.canvas.getContext("2d");
    if (!context) {
      this._setStatus("Could not capture the camera frame. Please use Take Photo or upload an image.", true);
      return;
    }
    context.drawImage(this.video, 0, 0, this.canvas.width, this.canvas.height);

    this.canvas.toBlob((blob) => {
      if (!blob) {
        this._setStatus("The photo could not be prepared. Please capture again.", true);
        return;
      }
      this.capturedBlob = blob;
      this._showPreview(blob);
      this.stopCamera();

      if (this.captureBtn) this.captureBtn.style.display = "none";
      if (this.retakeBtn) this.retakeBtn.style.display = "inline-flex";
      if (this.submitBtn) this.submitBtn.disabled = false;
      this._setStatus("Full sign photo captured. Review it, then submit for verification or registration.");
      this._setQrStatus("The complete photograph will be checked by SignSentry's QR and visual tamper-detection pipeline.", "success");

      // Keep standard multipart registration submissions compatible with camera capture.
      if (this.fileInput && typeof DataTransfer !== "undefined") {
        const transfer = new DataTransfer();
        transfer.items.add(new File([blob], "camera_capture.jpg", { type: "image/jpeg" }));
        this.fileInput.files = transfer.files;
      }
    }, "image/jpeg", 0.92);
  }

  retake() {
    this.capturedBlob = null;
    if (this.fileInput) this.fileInput.value = "";
    if (this.previewImg) this.previewImg.style.display = "none";
    if (this.placeholder) this.placeholder.style.display = "flex";
    if (this.submitBtn) this.submitBtn.disabled = true;
    this._revokePreviewUrl();
    this._setQrStatus("Ready to scan another sign photo.", "info");
    this.startCamera();
  }

  handleFileSelect(event) {
    const file = event.target.files && event.target.files[0];
    if (!file) return;
    if (this.fileInput) this.fileInput.removeAttribute("capture");
    this._useFile(file, false);
  }

  _useFile(file, cameFromDrop = false) {
    const allowedTypes = ["image/png", "image/jpeg", "image/webp"];
    if (!file.type || !allowedTypes.includes(file.type)) {
      this._clearSelectedImage();
      this._setStatus("Please choose a PNG, JPG/JPEG, or WEBP image file.", true);
      this._setQrStatus("Unsupported file type. Please choose a PNG, JPG/JPEG, or WEBP image.", "warning");
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      this._clearSelectedImage();
      this._setStatus("This image is larger than 10 MB. Choose a smaller image.", true);
      this._setQrStatus("This image exceeds the 10 MB upload limit.", "warning");
      return;
    }

    this.stopCamera();
    this.capturedBlob = file;
    if (cameFromDrop && this.fileInput && typeof DataTransfer !== "undefined") {
      const transfer = new DataTransfer();
      transfer.items.add(file);
      this.fileInput.files = transfer.files;
    }

    this._showPreview(file);
    if (this.captureBtn) this.captureBtn.style.display = "none";
    if (this.retakeBtn) this.retakeBtn.style.display = "none";
    if (this.submitBtn) this.submitBtn.disabled = false;
    this._setStatus(`Selected image: ${file.name}`);
    this._setQrStatus("Image selected. SignSentry will decode its QR code and compare the complete sign photo.", "success");
  }

  getImageFile() {
    if (this.capturedBlob) {
      if (typeof File !== "undefined" && this.capturedBlob instanceof File) return this.capturedBlob;
      return new File([this.capturedBlob], "camera_capture.jpg", { type: "image/jpeg" });
    }
    if (this.fileInput && this.fileInput.files && this.fileInput.files[0]) {
      return this.fileInput.files[0];
    }
    return null;
  }
}
