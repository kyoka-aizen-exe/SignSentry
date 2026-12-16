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

- The **Use Phone Camera / Upload** control asks mobile browsers to prefer the rear camera. Depending on the phone/browser it may show a camera option or a photo picker.
- When opening the app by a private Wi-Fi IP over plain HTTP, the browser may block the live **Open Camera** preview because `getUserMedia()` requires a secure context (HTTPS, or localhost on the same device).
- For this local-network demo, use **Use Phone Camera / Upload**, take the photo, confirm its preview, then submit it. Live preview can be enabled when the app is served through HTTPS.

## Test the complete flow

1. Create a demo account.
2. Open **Register New Sign**.
3. Register a clear photo of a genuine QR payment sign. Include the full printed sign, surrounding branding, text, and borders. The QR must be readable.
4. Open **Scan and Verify** and select the sign you registered.
5. Upload/capture a new photo of the *same unchanged sign*. It should normally report **MATCH** or request a retake if the image is poor.
6. Register or use a separate test sign with a different QR payload, then scan it against the first reference. It should report **POSSIBLE TAMPERING** when the changed QR is readable and the photo can be aligned.
7. Open the result report and inspect the registered original, new photo, alignment, heatmap, and annotated image.
8. Check **Scan History** and **Security Reports**.

Use only QR codes and test payment signs that you own or are authorized to test. Do not make a real payment during a demo.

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

## Demo limitation

The visual analysis uses image-processing heuristics and should be presented as a **tamper-warning aid**, not as a certified fraud detector. A low-quality or poorly aligned photograph can produce **RETAKE PHOTO**. A match means the captured image appears consistent with the stored reference; it is not a guarantee that the merchant or payment destination is legitimate.
