# SignSentry — QR Payment Sign Security & Tamper Detection

> **Protect Every Scan. Detect Every Change.**

SignSentry is a local-first Flask and OpenCV web application. A business owner registers a photograph of a genuine payment QR sign. Later photographs are checked against that reference for QR payload changes, QR pattern differences, visual alterations, and possible sticker or occlusion signs.

**Important:** SignSentry reports visual consistency with a stored reference. It does not prove that a payment destination is safe, guarantee physical authenticity, or prevent all fraud. Always verify payment details with the payment provider before acting on a transaction.

## Features

- Business owner registration, sign-in, sign-out, and profile settings.
- Register a payment sign from a photo and decode its QR code.
- Select the correct QR when a sign contains multiple codes.
- Capture or upload a later photograph for verification.
- OpenCV pipeline: QR decoding and SHA-256 payload comparison, image-quality checks, perspective alignment, lighting normalization, SSIM and edge comparison, and experimental sticker/occlusion analysis.
- Match, possible-tampering, or retake-photo result with comparison images and diagnostics.
- Registered-sign list, per-sign detail, scan history, and security reports.
- Per-account data ownership checks; passwords are stored as password hashes.
- SQLite by default, with optional PostgreSQL connection string support.

## Requirements (Windows)

- Windows 10 or 11.
- Python 3.11 or 3.12 (64-bit recommended).
- Visual Studio Code (optional, recommended).
- A modern browser. On a phone, use Chrome or Safari.

## Run on your Windows laptop

Open PowerShell in the folder where you want the project and run:

```powershell
git clone https://github.com/kyoka-aizen-exe/SignSentry.git
cd SignSentry

py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell blocks virtual-environment activation, use this command for the current terminal only, then activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Create your local environment file and generate a private secret key:

```powershell
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
```

Open `.env` in VS Code and replace `SIGNSENTRY_SECRET_KEY` with the generated value. Keep this file private; never paste the value into a public issue or commit it to Git.

Start the app:

```powershell
python app.py
```

For the production WSGI entrypoint, run the app only behind HTTPS:

```powershell
$env:SIGNSENTRY_ENV="production"
$env:SIGNSENTRY_SESSION_SECURE="1"
python serve.py
```

Keep the Waitress listener on loopback (`SIGNSENTRY_HOST=127.0.0.1`) and expose it through an HTTPS reverse proxy such as Caddy or IIS Application Request Routing. Do not expose `serve.py` directly to the internet. Set `SIGNSENTRY_UPLOAD_FOLDER` to a private persistent directory outside the web root and include it in backups and retention procedures.

Open **http://127.0.0.1:5000** on the laptop. The first page is the SignSentry login screen. Choose **Create an account** to make a demo business account.

The app creates its SQLite database at `instance/signsentry.db` and its uploaded images under `uploads/` automatically. Keep those folders on the same computer: this is local storage, not a hosted database or cloud image store.

## Open SignSentry on your phone (same Wi-Fi)

The app listens on `0.0.0.0:5000` by default so another device on your **trusted home/lab Wi-Fi** can reach it.

1. Connect the phone and laptop to the same Wi-Fi network.
2. Keep `python app.py` running on the laptop.
3. On Windows, open PowerShell in a second window and run:

   ```powershell
   ipconfig
   ```

4. Find the active Wi-Fi adapter's **IPv4 Address**, for example `192.168.1.23`.
5. On the phone, open Chrome/Safari and visit `http://192.168.1.23:5000`, replacing the example IP with your laptop's address.
6. Sign in using the same account.

If Windows Firewall asks whether Python can accept network connections, allow it only on **Private networks**. If the phone cannot connect, check that both devices are on the same Wi-Fi, the laptop is awake, the server is still running, and the private-network firewall rule allows Python. Guest Wi-Fi or router client isolation may block device-to-device connections.

### Using the phone camera

The registration and verification pages provide four photo options:

- **Scan with Camera** opens a live rear-camera preview on HTTPS or localhost. On browsers that support the native `BarcodeDetector` API, SignSentry shows when one or more QR codes are visible. The browser does not display or log the QR payload.
- **Capture Full Sign Photo** saves the complete camera frame. Keep the QR, merchant name/logo, sticker, and surrounding area in view; do not crop to only the QR, because the server's visual tamper checks need the full sign.
- **Take Photo** opens the phone's native camera picker using the rear-camera capture hint.
- **Choose from Gallery** opens the device's normal image picker for an existing PNG, JPG/JPEG, or WEBP file.

Live QR detection is a convenience indicator only. The server still decodes the submitted image and runs the verification pipeline. If a browser does not support live QR detection, manual photo capture and server-side QR decoding remain available.

When opening the app from a phone using a private Wi-Fi IP over plain HTTP, the browser may block live camera preview because `getUserMedia()` requires a secure context (HTTPS, or localhost on the same device). In that case, use **Take Photo** or **Choose from Gallery**. Live preview can be enabled when the app is served through HTTPS.

## Test the complete flow

1. Create a demo account and open **Register New Sign**.
2. Register [`sample_qr_a.png`](demo_assets/sample_qr_a.png) from `demo_assets`.
3. Open **Scan and Verify**, select the sign, and submit the same QR image. It should report **MATCH**.
4. Verify the same registered sign using [`sample_qr_b.png`](demo_assets/sample_qr_b.png). It should report **POSSIBLE TAMPERING** because its payload differs.
5. Open the result report to inspect the images and diagnostics, then check **Scan History** and **Security Reports**.

These sample QRs contain demo text only; they are not payment codes. On a phone, download the PNGs and choose them through **Use Phone Camera / Upload**, or display one on another screen and take a photo. Do not make a real payment during a demo.

## Run automated tests

With the virtual environment active:

```powershell
python -m pytest -v
```

Or run directly without activation:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Tests cover core image-comparison scenarios (same sign, changed QR, covered content, perspective and lighting changes), image-quality rejection, multiple QR detection, account separation, uploads, and authenticated routes.

## Database and storage notes

- **Default/recommended for a laptop demo:** SQLite. No separate database account or Supabase setup is required.
- **Optional PostgreSQL:** set `DATABASE_URL` in `.env` to a PostgreSQL connection string. The SQL schema is in `supabase_schema.sql`.
- **Important storage limitation:** uploaded reference, scan, and result images remain in the local `uploads/` folder even when PostgreSQL is configured. A hosted deployment needs persistent private file storage and deployment-specific secret/environment configuration; simply adding a Supabase database URL does not upload images to Supabase Storage.

## Troubleshooting

**`py -3.11` not found:** Install 64-bit Python 3.11 or 3.12, reopen PowerShell, and check `py --list`.

**`pip install` fails:** Ensure you are using 64-bit Python 3.11/3.12 and that the virtual environment is active. Then retry `python -m pip install --upgrade pip` followed by `pip install -r requirements.txt`.

**Port 5000 already in use:** Set a different port for this terminal and restart:

```powershell
$env:SIGNSENTRY_PORT = "5001"
python app.py
```

Use the matching port in the browser address.

**Phone cannot connect:** Verify same Wi-Fi, use the laptop's Wi-Fi IPv4 address (not `127.0.0.1`), keep the server window open, and permit Python on a Private firewall network.

**Camera does not open:** On a phone using the laptop's HTTP Wi-Fi address, use the file-upload/take-photo control. Live browser camera preview needs HTTPS. On the laptop, `http://127.0.0.1:5000` is considered a secure context by modern browsers.

**QR code is not detected:** Photograph the complete sign straight-on, with good lighting and focus. Avoid glare, motion blur, cropped edges, and tiny QR codes. Uploads are limited to 10 MB and supported formats are PNG, JPG/JPEG, and WEBP.

## Project structure

```text
SignSentry/
├── app.py
├── auth.py
├── config.py
├── models.py
├── utils.py
├── computer_vision/
├── routes/
├── templates/
├── static/css/
├── static/js/
├── uploads/
├── instance/
├── tests/
├── requirements.txt
├── supabase_schema.sql
└── README.md
```

## Understanding results

SignSentry compares each photo with your saved reference; it does not certify a sign or payment destination as safe. A blurry or poorly aligned photo may need to be retaken. Always confirm payment details with your payment provider before paying.
