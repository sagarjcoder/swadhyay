# Deploy Swadhyay on gosagar.com

This setup uses a fresh Ubuntu VPS with [Docker Engine and the Compose plugin](https://docs.docker.com/engine/install/ubuntu/), Bash, OpenSSL and Python 3. It expects a domain on Cloudflare DNS, a Vercel project, a Sarvam key and a STARTTLS email relay for guardian and password reset codes. Use the three hostnames below. Keep the existing nameservers, root domain, website and mail records unchanged.

The browser calls Next.js at /v1. The Next.js server presents a Cloudflare Access service token on each request to FastAPI. The browser connects directly to the voice hostname using a single-use ticket that expires after 30 seconds. Only cloudflared connects the two services to the public internet. PostgreSQL uses a separate internal network and persistent volume. No container publishes host ports.

## 1. Protect the API and create the tunnel

1. Use the production URL `https://swadhyay.gosagar.com`. Use this exact value on both sides without a trailing slash. Avoid wildcard origins and leave production credentials out of previews.
2. In Cloudflare Zero Trust, [create a service token](https://developers.cloudflare.com/cloudflare-one/access-controls/service-credentials/service-tokens/) for Vercel. Save the client ID and secret in Vercel Production. Create a self-hosted Access application for the **entire** `swadhyay-api.gosagar.com` hostname. Give it a **Service Auth** policy allowing only this token. Do this before publishing the route. Without Access, anyone can call the API directly.
3. [Create a remotely managed Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/get-started/create-remote-tunnel/). Copy only its token into the VPS configuration. Compose runs the connector. Skip the dashboard's command to install another copy.
4. Add these published application routes in Networking → Tunnels → your tunnel → Routes. Choose Published application. Cloudflare creates the proxied DNS records for both routes. The HTTP targets are Docker service names. Leave the path on the forwarded request intact.

| Public hostname | Path filter | Internal HTTP service |
| --- | --- | --- |
| swadhyay-api.gosagar.com | `^/v1/.*$` | `http://api:8000` |
| swadhyay-voice.gosagar.com | `^/voice$` | `http://voice:8001` |

Keep the voice hostname outside the API's Access policy. It uses the app ticket and origin checks. Enable WebSockets, bypass caching on these hosts and rate-limit voice handshakes. Rate-limit signup, login, email and expensive requests on the Vercel side, where the user's IP is available. Set a spending limit or alerts for Sarvam.

Do not point public A or AAAA records at the VPS. Keep inbound app and database ports closed. Allow SSH only from a trusted source, verifying a second SSH session before changing firewall rules. Allow outbound DNS, HTTPS, SMTP and [tunnel traffic](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/tunnel-with-firewall/). Review other DNS records and outgoing mail headers for IP leaks.

## 2. Start the VPS services

Use the repository containing these changes or unpack the supplied VPS archive. For an archive uploaded to your home directory on a new VPS, run

```sh
mkdir -p ~/swadhyay
tar -xzf ~/swadhyay-gosagar-vps.tar.gz -C ~/swadhyay
cd ~/swadhyay
docker compose version
./deploy/vps.sh init
nano .env.vps
```

Run init once. It generates separate database passwords and writes a private file. ALLOWED_ORIGINS is already filled in. Enter SARVAM_API_KEY, TUNNEL_TOKEN and SMTP settings. Use port 587 with STARTTLS or another STARTTLS port supported by your relay. Enclose values containing dollar signs or spaces in single quotes. Keep the file private and out of Git. The tunnel token and Access credentials are different.

```sh
./deploy/vps.sh check
./deploy/vps.sh up
./deploy/vps.sh status
```

Use the VPS script on this server. The default compose.yaml runs the local development stack including Mailpit. Check that db, api and voice are healthy and the tunnel shows Connected in Cloudflare. If a service fails, inspect its logs privately, for example `docker compose --env-file .env.vps -f compose.vps.yaml logs --tail 50 api`. Avoid printing the full resolved Compose configuration because it contains secrets.

## 3. Configure the frontend

In the Vercel project, add `swadhyay.gosagar.com` under Settings → Domains. Copy the exact CNAME target shown for this project. In Cloudflare DNS for gosagar.com, add one CNAME with the name `swadhyay` and that target, set to DNS only. Complete any verification requested by Vercel and wait for a valid certificate. The frontend connects to Vercel, never to the VPS IP. See [Vercel’s Cloudflare guide](https://vercel.com/docs/integrations/external-platforms/cloudflare).

Deploy the **updated** source to Vercel with project root `apps/web` (or `.` if using the standalone web archive), framework Next.js and the default build command. Enable Fluid compute and pick a function region near the VPS. Set these Production variables using [the template](deploy/vercel.env.example) before deploying.

| Variable | Example or source |
| --- | --- |
| ALLOWED_ORIGINS | https://swadhyay.gosagar.com |
| API_BASE_URL | https://swadhyay-api.gosagar.com |
| VOICE_PUBLIC_URL | wss://swadhyay-voice.gosagar.com/voice |
| CF_ACCESS_CLIENT_ID | Cloudflare Access service token ID |
| CF_ACCESS_CLIENT_SECRET | Cloudflare Access service token secret |

Keep the credentials server-side. Do not use a NEXT_PUBLIC prefix for them. Redeploy after changing variables. If the final Vercel address changes, update both environments and run the VPS up command again.

The default Vercel build limits uploads to 4 MiB. Local builds keep 10 MiB. To restore 10 MiB on Vercel, first enable [larger request bodies](https://vercel.com/docs/functions/limitations) on an eligible project, including the required memory setting, then set VERCEL_SUPPORT_LARGE_REQUEST_BODY=1 and redeploy.

## 4. Verify before sharing

- Open `https://swadhyay-api.gosagar.com/v1/health` without a token. Access must deny the request. If it returns application JSON, stop the tunnel with `docker compose --env-file .env.vps -f compose.vps.yaml stop tunnel` and fix the policy.
- Open `https://swadhyay.gosagar.com/v1/health` and check for `{"status":"ok"}`. A 502 can indicate a bad Access token, incorrect tunnel route or unhealthy API.
- Use a test adult account. Check signup, login, logout, a lesson, a small upload, password reset delivery and deletion. Check the session cookie is Secure and HttpOnly. Try a microphone call and confirm the browser uses the WSS hostname. Test concurrent calls before inviting multiple judges.
- Verify public DNS and browser network requests show only the intended hostnames. Keep production secrets, server IP and real learner data out of screenshots.

## Updates and recovery

Run `./deploy/vps.sh backup` before each update. The script checks the archive listing. Encrypt a copy and store it off the VPS. Practice restoring to a separate disposable database. Keep the previous release archive and matching Vercel deployment. Unpack updates into the same directory, preserve .env.vps and run `./deploy/vps.sh up`. The app applies its schema at startup, so check database compatibility before rolling back both services.

To verify a backup on a separate test instance with the same roles, substitute your dump name and use a fresh database.

```sh
docker compose --env-file .env.vps -f compose.vps.yaml exec -T db createdb -U postgres restore_check
docker compose --env-file .env.vps -f compose.vps.yaml exec -T db pg_restore --exit-on-error -U postgres -d restore_check < backups/your-backup.dump
```

The initialization SQL runs only on a new volume. Changing the password variables alone will not rotate an existing database password. Never delete the production volume to fix a login error. For a temporary demo, remove public routes and revoke both Cloudflare tokens after judging. Retain or delete demo data according to your privacy commitments.
