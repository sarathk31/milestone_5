# Connect Google Docs and Gmail (one time, about 15 minutes)

The app writes to **one Google Doc** (the log) and creates **Gmail drafts**. It never sends email. A personal Gmail
account works; a work Google account may block unverified apps.

## 1. Create the log document
Create a Google Doc named, for example, `Groww Weekly Pulse Log`. Copy its ID from the URL:
`https://docs.google.com/document/d/`**`THIS_PART`**`/edit`. This is `GOOGLE_DOC_ID`.

## 2. Create an OAuth client in Google Cloud
1. Open <https://console.cloud.google.com/> and create a project (e.g. `review-pulse`).
2. **APIs & Services → Library**: enable **Google Docs API** and **Gmail API**.
3. **APIs & Services → OAuth consent screen** (Google Auth Platform → Branding/Audience):
   user type **External**, app name `Review Pulse`, your email as support and developer contact.
   Under **Audience → Test users**, add your own Gmail address.
4. **Credentials → Create credentials → OAuth client ID → Desktop app**. Copy the **Client ID** and **Client secret**.

## 3. Get a refresh token (on your computer)
Put the Client ID and secret in `.env` (`GOOGLE_CLIENT_ID=`, `GOOGLE_CLIENT_SECRET=`), then in the Cursor terminal,
from the project folder:

```powershell
python setup/google_auth.py
```

A browser tab opens. Sign in with the test user, click Continue on "Google hasn't verified this app", and allow the
two permissions (Docs, and Gmail drafts). The script saves `GOOGLE_REFRESH_TOKEN` straight into `.env` without
printing it, and asks you to choose an `APPROVAL_PASSCODE` if you haven't set one. For Vercel, run it with
`--print` to see the token once and paste it into the environment variables.

If you see "Access blocked: … has not completed the Google verification process", your account is not in
**Audience → Test users**. Add it, wait a minute and run the script again.

> While the consent screen is in **Testing** status, Google expires refresh tokens after 7 days. Run step 3 again
> shortly before your demo or submission, or publish the consent screen (it will show an "unverified app" warning,
> which is fine for your own account).

## 4. Add environment variables in Vercel
**Settings → Environment Variables**, then redeploy:

| Name | Value |
|---|---|
| `GOOGLE_CLIENT_ID` | from step 2 |
| `GOOGLE_CLIENT_SECRET` | from step 2 |
| `GOOGLE_REFRESH_TOKEN` | from step 3 |
| `GOOGLE_DOC_ID` | from step 1 |
| `APPROVAL_PASSCODE` | a passcode only you know; the approval step asks for it |
| `APPROVAL_SECRET` | any long random string (signs approval tokens) |
| `DRAFT_TO` | optional: the address to put in the draft's To field |
| `GROQ_API_KEY` | optional: lets the LLM polish the pulse wording (validated; falls back to the template) |

For local runs, put the same lines in a `.env` file in the project folder (it is git-ignored).

When these are set, the badge in the app changes from **Dry run** to **Google connected**.
