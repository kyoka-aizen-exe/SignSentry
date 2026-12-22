/**
 * SignSentry Verification Pipeline UI Controller
 * Submits the captured/uploaded image to /api/verify while updating
 * the live processing stage checklist.
 */
document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("verifyForm");
  if (!form) return;

  const cam = new SignCameraCapture({
    videoId: "camVideo",
    canvasId: "camCanvas",
    previewId: "camPreview",
    placeholderId: "camPlaceholder",
    fileInputId: "imageInput",
    openCamBtnId: "openCamBtn",
    captureBtnId: "captureBtn",
    retakeBtnId: "retakeBtn",
    statusId: "camStatus",
    qrStatusId: "qrScanStatus",
    takePhotoBtnId: "takePhotoBtn",
    galleryBtnId: "galleryBtn",
    submitBtnId: "verifySubmitBtn",
    scanQrBtnId: "scanQrBtn",
    signSelectId: "sign_id",
    qrResolveUrl: form.dataset.qrResolveUrl,
    qrImageResolveUrl: form.dataset.qrImageResolveUrl,
    csrfToken: form.querySelector('input[name="csrf_token"]')?.value,
  });

  const progressCard = document.getElementById("progressCard");
  const errorBox = document.getElementById("verifyError");
  const submitBtn = document.getElementById("verifySubmitBtn");
  const stepEls = Array.from(document.querySelectorAll(".pipeline-step"));

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const imgFile = cam.getImageFile();
    if (!imgFile) {
      errorBox.textContent = "Please capture or upload a photograph of the payment sign first.";
      errorBox.style.display = "block";
      return;
    }

    errorBox.style.display = "none";
    submitBtn.disabled = true;
    progressCard.style.display = "block";

    // Animate through stages while actual backend CV pipeline executes
    let currentStep = 0;
    stepEls.forEach((el) => el.classList.remove("active", "done"));
    if (stepEls[0]) stepEls[0].classList.add("active");

    const timer = setInterval(() => {
      if (currentStep < stepEls.length - 1) {
        stepEls[currentStep].classList.remove("active");
        stepEls[currentStep].classList.add("done");
        currentStep += 1;
        stepEls[currentStep].classList.add("active");
      }
    }, 350);

    try {
      const formData = new FormData(form);
      formData.set("image", imgFile);

      const resp = await fetch(form.dataset.apiUrl, {
        method: "POST",
        body: formData,
      });

      clearInterval(timer);
      const data = await resp.json();

      if (!resp.ok) {
        progressCard.style.display = "none";
        submitBtn.disabled = false;
        errorBox.textContent = data.error || "Verification failed. Please try again.";
        errorBox.style.display = "block";
        return;
      }

      stepEls.forEach((el) => {
        el.classList.remove("active");
        el.classList.add("done");
      });

      window.location.href = data.redirect_url;
    } catch (err) {
      clearInterval(timer);
      progressCard.style.display = "none";
      submitBtn.disabled = false;
      errorBox.textContent = "Network error while communicating with the verification server.";
      errorBox.style.display = "block";
    }
  });
});
