# Deploying the app

The daily job fills Neon, and Streamlit Community Cloud shows it. Both are free. Everything here
can be done in a phone's browser.

## 1. Fill Neon
This writes to the Neon database. It needs the repository secret `NEON_PIPELINE_URL`, the
`pipeline_rw` address without `-pooler`.

1. On GitHub open **Actions > Daily replay > Run workflow**, with `days` = 1. An empty database
   gets everything up to 31 May 2018.
2. Run it again with `days` = 8. That loads and scores 1 to 8 June, so a week of scored orders is
   visible.
3. To keep it moving by itself, open **Settings > Secrets and variables > Actions > Variables** and
   set `REPLAY_ENABLED` to `true`. It then moves one day each morning at 08:17 UTC.

## 2. Create the app
1. Sign in at [share.streamlit.io](https://share.streamlit.io) with GitHub and choose **Create app**.
2. Repository `Miracle-026/ecommerce-delivery-pipeline`, branch `main`, file `app/streamlit_app.py`.
3. In **Advanced settings** choose Python 3.12, and paste one secret:

   ```toml
   DATABASE_URL = "the NEON_APP_URL value, for the app_ro user"
   ```

   Use the `app_ro` address, never `pipeline_rw`. `app_ro` can only read `marts` and `ops`, so even
   a mistake in the app cannot change or delete data.

## 3. Check it
- Open the link in a private window. All four pages should load.
- **Risk** lists scored orders, and **Monitoring** shows the runs.
- To see the outage message, change the host in the secret, reload, then put it back.

The app sleeps after a quiet period and shows a button to wake it. Neon sleeps too, so the first page
can take a few seconds.
