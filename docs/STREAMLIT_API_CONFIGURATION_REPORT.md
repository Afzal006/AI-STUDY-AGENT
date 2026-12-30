# STUDYMATE AI: Streamlit API and Credential Configuration Report

**Audit scope:** complete project checkout, excluding `.venv`, `node_modules`, `.git`, caches, and generated build folders.  
**Status:** **Not deployment-ready.** Required secrets are not present in the repository, and the checkout is missing the `backend/app` package imported by `streamlit_app.py`.

No secret values are reproduced in this report.

## 1. Audit result

The repository contains configuration templates and application references, but no real `.env`, Streamlit `secrets.toml`, Firebase service-account file, OAuth credential file, or database credential file. The only environment template is `.env.example`; the Firebase alias template is `.firebaserc.example`.

The application loads top-level Streamlit secrets into `os.environ` in `streamlit_app.py`, including Gemini, Firebase, authentication, database, and CORS settings. It also accepts a nested `[firebase_service_account]` table and converts it to `FIREBASE_SERVICE_ACCOUNT_JSON`.

## 2. Credential and configuration inventory

| Credential/configuration | Provider | Required? | Existing state | Exact configuration location | Application use | Streamlit Secret? | Frontend-safe? |
|---|---|---|---|---|---|---|---|
| `GEMINI_API_KEY` | Google Gemini | Required for live AI tutor/material/quiz features | Missing real value; empty template | `.env.example`, `streamlit_app.py`, `.streamlit/secrets.toml.example` | Yes | Yes | No |
| `GEMINI_MODEL` | Google Gemini | Optional; needed to select the model | Example model configured | `.env.example`, `streamlit_app.py`, `.streamlit/secrets.toml.example` | Yes | Yes | Not sensitive |
| `FIREBASE_WEB_API_KEY` | Firebase Authentication | Required for Firebase email/password auth and password reset | Missing real value; missing from `.env.example` | `streamlit_app.py`, `.streamlit/secrets.toml.example` | Yes | Yes | Intended public web identifier; still restrict Firebase API usage |
| `FIREBASE_PROJECT_ID` | Firebase | Required for Firebase integrations | Missing real value | `.env.example`, `streamlit_app.py`, `.firebaserc.example`, `.streamlit/secrets.toml.example` | Yes | Yes | Public project identifier |
| `FIREBASE_STORAGE_BUCKET` | Firebase Storage | Required if PDF/material Storage is used | Missing real value | `.env.example`, `streamlit_app.py`, `.streamlit/secrets.toml.example` | Yes | Yes | Public bucket identifier |
| `FIREBASE_SERVICE_ACCOUNT_JSON` | Firebase Admin SDK | Required for Admin SDK if not using file path or nested table | Missing real value | `.env.example`, `streamlit_app.py`, `.streamlit/secrets.toml.example` | Yes, downstream configuration | Yes | No; never expose to browser |
| `FIREBASE_SERVICE_ACCOUNT_PATH` | Firebase Admin SDK | Alternative to JSON credentials | Missing real value | `.env.example`, `streamlit_app.py`, `.streamlit/secrets.toml.example` | Yes, downstream configuration | Optional in Cloud; file path must exist on server | No |
| `[firebase_service_account]` | Firebase Admin SDK | Alternative to flat JSON credentials | Example placeholders only | `streamlit_app.py`, `.streamlit/secrets.toml.example` | Yes | Yes | No; never expose to browser |
| `AUTH_MODE` | Application authentication | Optional; `firebase` or `auto` required for Firebase auth path | Example `auto` in template | `.env.example`, `streamlit_app.py`, `.streamlit/secrets.toml.example` | Yes | Yes | Not sensitive |
| `LOCAL_JWT_SECRET` | Application JWT auth | Required only if local JWT auth is used | Placeholder only; not a production secret | `.env.example`, `streamlit_app.py`, `.streamlit/secrets.toml.example` | Yes | Yes | No |
| `DATABASE_URL` | SQL database | Optional because SQLite fallback is described | Missing real value; blank template | `.env.example`, `streamlit_app.py`, `.streamlit/secrets.toml.example` | Yes, downstream configuration | Yes if PostgreSQL/database is used | No |
| `FRONTEND_URL` | CORS/origin configuration | Required for production CORS if enforced | Example localhost only | `.env.example`, `streamlit_app.py`, `.streamlit/secrets.toml.example` | Yes | Yes | Not sensitive |
| `VITE_FIREBASE_API_KEY` | Firebase web app | Required only for a Vite frontend | Empty template; no frontend source exists | `.env.example` | Not used by this Streamlit entry point | No; frontend build environment instead | Intended public web identifier |
| `VITE_FIREBASE_AUTH_DOMAIN` | Firebase web app | Required only for a Vite frontend | Empty template | `.env.example` | Not used by this Streamlit entry point | No; frontend build environment instead | Intended public web identifier |
| `VITE_FIREBASE_PROJECT_ID` | Firebase web app | Required only for a Vite frontend | Empty template | `.env.example` | Not used by this Streamlit entry point | No; frontend build environment instead | Intended public web identifier |
| `VITE_FIREBASE_STORAGE_BUCKET` | Firebase web app | Required only for a Vite frontend | Empty template | `.env.example` | Not used by this Streamlit entry point | No; frontend build environment instead | Intended public web identifier |
| `VITE_FIREBASE_MESSAGING_SENDER_ID` | Firebase web app | Required only for a Vite frontend | Empty template | `.env.example` | Not used by this Streamlit entry point | No; frontend build environment instead | Intended public web identifier |
| `VITE_FIREBASE_APP_ID` | Firebase web app | Required only for a Vite frontend | Empty template | `.env.example` | Not used by this Streamlit entry point | No; frontend build environment instead | Intended public web identifier |
| `VITE_API_URL` | Backend API URL | Required only for a Vite frontend | Localhost example | `.env.example` | Not used by this Streamlit entry point | No; frontend build environment instead | Not sensitive |
| `MAX_UPLOAD_MB` | Upload limit | Optional application setting | Example `15` | `.env.example` | Not read by `streamlit_app.py`; backend settings would normally read it | Optional | Not sensitive |
| OAuth client ID/secret/token | OAuth provider | Not configured/evidenced | None found | Not present | No OAuth flow found | Only if an integration is later added | No |
| Supabase URL/key/RLS configuration | Supabase | Legacy documentation only | References in README only | `README.md` | No current Supabase implementation in checkout | No | No |

## 3. Missing, mismatched, and unused configuration

1. No real Gemini API key is present.
2. No real Firebase web API key, project ID, storage bucket, or Admin credentials are present.
3. `FIREBASE_WEB_API_KEY` is read by `streamlit_app.py` but is absent from `.env.example`; the template only contains `VITE_FIREBASE_API_KEY`.
4. The Gemini model is present only as a template/example value.
5. The `.env.example` local JWT placeholder must not be used in production.
6. The database URL is empty. The application can only use a database fallback if the missing backend modules implement that fallback.
7. The Firebase project alias is a placeholder.
8. `firebase.json` targets `frontend/dist`, but no `frontend` directory or build output exists in this checkout.
9. `streamlit_app.py` imports `backend/app`, but no `backend` directory exists in this checkout. Deployment cannot succeed until this missing application code is restored or imports are corrected.
10. README describes Supabase/FastAPI/Vite/Render/Vercel architecture that is not present in this checkout. Supabase references are stale for the Streamlit/Firebase goal.
11. The repository's ignore rules were stored as `.gitignore.txt`, so Git did not recognize them. A root `.gitignore` has now been added.
12. No real service-account JSON or private key is tracked.
13. No OAuth credentials or additional third-party API credentials were found.

## 4. Obtain credentials

### Gemini

1. Open Google AI Studio.
2. Select or create a Google Cloud project.
3. Create an API key for the Gemini API.
4. Restrict the key to Gemini API usage and, where supported, application/network restrictions.
5. Put the key in Streamlit Secrets as `GEMINI_API_KEY`.
6. Select an available model and enter its exact model identifier as `GEMINI_MODEL`.

### Firebase web application

1. Open Firebase Console and select or create the project.
2. Go to Project settings -> General -> Your apps.
3. Add or select a Web app.
4. Copy the Web API key, project ID, auth domain, storage bucket, messaging sender ID, and app ID.
5. Enable Email/Password in Authentication -> Sign-in method.
6. Add the deployed Streamlit domain to Authentication -> Settings -> Authorized domains.
7. Enter `FIREBASE_WEB_API_KEY`, `FIREBASE_PROJECT_ID`, and `FIREBASE_STORAGE_BUCKET` in Streamlit Secrets.

### Firebase Admin SDK

Only configure this if the application must use Firebase Admin SDK, Firestore server access, or server-side Storage operations.

1. Open Firebase Console -> Project settings -> Service accounts.
2. Generate a new private key.
3. Download the JSON once and store it in a password-protected local location.
4. Prefer the nested `[firebase_service_account]` table in Streamlit Secrets, using the downloaded JSON fields.
5. Alternatively, set `FIREBASE_SERVICE_ACCOUNT_JSON` to the full JSON string.
6. Never place this JSON in a Vite variable, HTML, JavaScript, or public repository file.

If the private key is compromised, revoke/rotate it from Google Cloud IAM rather than merely deleting it from the repository.

### Database

1. If SQLite/local fallback is acceptable, leave `DATABASE_URL` empty.
2. If PostgreSQL is required, provision it through a managed provider.
3. Copy the server-side connection URL into `DATABASE_URL`.
4. Never place a database URL in frontend code or public configuration.

### Local JWT

Generate a high-entropy random value outside this repository and put it in `LOCAL_JWT_SECRET` only if local JWT authentication is used. Do not use the template placeholder.

### Production origin

Set `FRONTEND_URL` to the exact deployed application origin, including `https://`, with no trailing path unless required by the application.

## 5. Streamlit Community Cloud Secrets

Enter placeholders only as a guide, replacing every `YOUR_*` value with a real value. Do not copy real credentials into Git.

```toml
GEMINI_API_KEY = "YOUR_GEMINI_API_KEY"
GEMINI_MODEL = "gemini-3.5-flash-lite"

FIREBASE_WEB_API_KEY = "YOUR_FIREBASE_WEB_API_KEY"
FIREBASE_PROJECT_ID = "YOUR_FIREBASE_PROJECT_ID"
FIREBASE_STORAGE_BUCKET = "YOUR_PROJECT_ID.firebasestorage.app"

AUTH_MODE = "firebase"
LOCAL_JWT_SECRET = "YOUR_LONG_RANDOM_SERVER_SIDE_JWT_SECRET"
DATABASE_URL = ""
FRONTEND_URL = "https://YOUR_DEPLOYED_APP_ORIGIN"

FIREBASE_SERVICE_ACCOUNT_PATH = ""
FIREBASE_SERVICE_ACCOUNT_JSON = ""

[firebase_service_account]
type = "service_account"
project_id = "YOUR_FIREBASE_PROJECT_ID"
private_key_id = "YOUR_PRIVATE_KEY_ID"
private_key = "-----BEGIN PRIVATE KEY-----\nYOUR_KEY\n-----END PRIVATE KEY-----\n"
client_email = "firebase-adminsdk-YOUR_ID@YOUR_PROJECT_ID.iam.gserviceaccount.com"
client_id = "YOUR_CLIENT_ID"
auth_uri = "https://accounts.google.com/o/oauth2/auth"
token_uri = "https://oauth2.googleapis.com/token"
auth_provider_x509_cert_url = "https://www.googleapis.com/oauth2/v1/certs"
client_x509_cert_url = "https://www.googleapis.com/robot/v1/metadata/x509/YOUR_SERVICE_ACCOUNT_EMAIL"
universe_domain = "googleapis.com"
```

The nested `firebase_service_account` table is the recommended Cloud option. If using `FIREBASE_SERVICE_ACCOUNT_JSON`, do not also populate the nested table. The downloaded private key must remain server-side.

## 6. Deployment readiness

Do not claim deployment readiness until all of the following are true:

- The missing `backend/app` source is restored or `streamlit_app.py` imports are corrected.
- Real Gemini and Firebase credentials are entered into Streamlit Secrets.
- Firebase Authentication is enabled and the deployed domain is authorized.
- Firebase project IDs/buckets match the selected Firebase project.
- Firestore and Storage rules are deployed to the selected project.
- Firebase Admin credentials are configured if Admin SDK operations are required.
- Database configuration is selected explicitly.
- The production origin is set.
- A test login, password reset, Gemini request, Firestore read/write, and PDF upload have all succeeded.
- Secret scanning and ignore-rule checks pass on the final tracked files.

## 7. Security verification performed

- No real `.env`, `secrets.toml`, service-account JSON, PEM/key, OAuth, or database credential file was found in the repository.
- A tracked-secret pattern scan found no real API key or private key in source files.
- Firebase web API identifiers are placeholders or absent, and no private key value is embedded.
- The repository has a tracked `.gitignore.txt`, but Git did not recognize it. A proper root `.gitignore` was added.
- No credential rotation or revocation was performed.
