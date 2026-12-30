# Deploy Swadhyay on gosagar.com

This setup uses a fresh Ubuntu VPS with [Docker Engine and the Compose plugin](https://docs.docker.com/engine/install/ubuntu/), Bash, OpenSSL and Python 3. It expects a domain on Cloudflare DNS, a Vercel project and a Sarvam key. Use the three hostnames below. Keep the existing nameservers, root domain, website and mail records unchanged.

The browser calls Next.js at /v1. Next.js sends `API_SHARED_SECRET` as a bearer credential over HTTPS. FastAPI checks it before handling any request, including health checks. Learner sessions and ownership checks still apply. The public Next.js proxy still needs rate limits. The browser connects directly to the voice hostname using a single-use ticket that expires after 30 seconds. Only cloudflared connects the two services to the public internet. PostgreSQL uses a separate internal network and persistent volume. No container publishes host ports.

## 1. Protect the API and create the tunnel

1. Use the production URL `https://swadhyay.gosagar.com`. Use this exact value on both sides without a trailing slash. Avoid wildcard origins and leave production credentials out of previews.
2. In [Networking → Tunnels](https://developers.cloudflare.com/tunnel/get-started/), use the existing `SarvamHackathon` tunnel or create one. Keep its token on the VPS. Compose runs the connector. Skip the dashboard's standalone Docker command. The API key generated below is separate from the tunnel token.
3. After the updated API passes its local health check, go to the tunnel's Routes → Add route → Published application. Add both routes below. Cloudflare creates the proxied DNS records. The HTTP targets are Docker service names. Leave the path on the forwarded request intact.

| Public hostname | Path filter | Internal HTTP service |
| --- | --- | --- |
| swadhyay-api.gosagar.com | `^/v1/.*$` | `http://api:8000` |
| swadhyay-voice.gosagar.com | `^/voice$` | `http://voice:8001` |

The voice endpoint uses the app ticket and origin checks. Never send the shared secret to a browser or voice client. Enable WebSockets, bypass caching on these hosts and rate-limit voice handshakes. Rate-limit signup, login and expensive requests on the Vercel side, where the user's IP is available. Set a spending limit or alerts for Sarvam.

Do not point public A or AAAA records at the VPS. Keep inbound app and database ports closed. Allow SSH only from a trusted source, verifying a second SSH session before changing firewall rules. Allow outbound DNS, HTTPS and [tunnel traffic](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/tunnel-with-firewall/). Review other DNS records for IP leaks.

## 2. Start the VPS services

For an existing VPS checkout with `.env.vps`, run these commands after pushing the latest code. The last command adds a random secret if missing and preserves previous settings. Running it again keeps the same value.

```sh
cd ~/swadhyay
git pull --ff-only
./deploy/vps.sh ensure-secret
```

On a **new** VPS with no existing checkout, use these commands instead.

```sh
git clone https://github.com/sagarjcoder/swadhyay.git ~/swadhyay
cd ~/swadhyay
./deploy/vps.sh init
```

Open `nano .env.vps` privately. Copy the 64-character lowercase hexadecimal value of `API_SHARED_SECRET` into the same variable in Vercel Production. Preserve both database passwords. Set `SARVAM_API_KEY` and `TUNNEL_TOKEN`. Enclose values containing dollar signs or spaces in single quotes. Never paste this file into chat or Git.

```sh
./deploy/vps.sh check && ./deploy/vps.sh up
./deploy/vps.sh status
```

Use the VPS script on this server. The default compose.yaml runs the local development stack. Check that db, api and voice are healthy and the tunnel shows Connected in Cloudflare. If a service fails, inspect its logs privately, for example `docker compose --env-file .env.vps -f compose.vps.yaml logs --tail 50 api`. Avoid printing the full resolved Compose configuration because it contains secrets.

## 3. Configure the frontend

In the Vercel project, add `swadhyay.gosagar.com` under Settings → Domains. Copy the exact CNAME target shown for this project. In Cloudflare DNS for gosagar.com, add one CNAME with the name `swadhyay` and that target, set to DNS only. Complete any verification requested by Vercel and wait for a valid certificate. The frontend connects to Vercel, never to the VPS IP. See [Vercel’s Cloudflare guide](https://vercel.com/docs/integrations/external-platforms/cloudflare).

Deploy the **updated** source to Vercel with project root `apps/web`, framework Next.js and the default build command. Enable Fluid compute and pick a function region near the VPS. Set these Production variables using [the template](deploy/vercel.env.example) before deploying.

| Variable | Example or source |
| --- | --- |
| ALLOWED_ORIGINS | https://swadhyay.gosagar.com |
| API_BASE_URL | https://swadhyay-api.gosagar.com |
| VOICE_PUBLIC_URL | wss://swadhyay-voice.gosagar.com/voice |
| API_SHARED_SECRET | Same value as in the private VPS file |

Keep the credentials server-side. Mark the shared secret sensitive and remove any old Cloudflare service credentials from Vercel. If a deployment ran before the new settings were saved, redeploy it. Do not use a NEXT_PUBLIC prefix for them. If the final Vercel address changes, update both environments and run the VPS up command again.

The web proxy also accepts same-origin requests from `https://swadhyay-woad.vercel.app`. Signup and login on that alias need no extra configuration. For microphone calls from the alias, include both addresses in the VPS `ALLOWED_ORIGINS` (`https://swadhyay.gosagar.com,https://swadhyay-woad.vercel.app`) and run `./deploy/vps.sh up`. Voice connects directly to the VPS.

The default Vercel build limits uploads to 4 MiB. Local builds keep 10 MiB. To restore 10 MiB on Vercel, first enable [larger request bodies](https://vercel.com/docs/functions/limitations) on an eligible project, including the required memory setting, then set VERCEL_SUPPORT_LARGE_REQUEST_BODY=1 and redeploy.

## 4. Verify before sharing

After configuring the tunnel and deploying Vercel, run

```sh
curl -sS -o /dev/null -w '%{http_code}\n' https://swadhyay-api.gosagar.com/v1/health
curl -fsS https://swadhyay.gosagar.com/v1/health
```

- Expect `401` on the direct request and `{"status":"ok"}` through Vercel. A direct 200 means the route is unprotected. Stop the tunnel immediately with `docker compose --env-file .env.vps -f compose.vps.yaml stop tunnel` and check the running image and configuration.
- A 401 through Vercel usually means the secrets differ. Check tunnel routes and container health for a 502.
- Use a test adult account. Check signup, login, logout, a lesson, a small upload, a profile update and deletion. Check the session cookie is Secure and HttpOnly. Try a microphone call and confirm the browser uses the WSS hostname. Test concurrent calls before inviting multiple judges.
- Verify public DNS and browser network requests show only the intended hostnames. Keep production secrets, server IP and real learner data out of screenshots.

## Updates and recovery

Run `./deploy/vps.sh backup` before each update. The script checks the archive listing. Encrypt a copy and store it off the VPS. Practice restoring to a separate disposable database. Keep the previous Git revision and matching Vercel deployment. Run `git pull --ff-only` in the same directory, preserve .env.vps and run `./deploy/vps.sh up`. Keep the tunnel stopped if reverting to a version without API authentication. The app applies its schema at startup, so check database compatibility before rolling back both services.

To verify a backup on a separate test instance with the same roles, substitute your dump name and use a fresh database.

```sh
docker compose --env-file .env.vps -f compose.vps.yaml exec -T db createdb -U postgres restore_check
docker compose --env-file .env.vps -f compose.vps.yaml exec -T db pg_restore --exit-on-error -U postgres -d restore_check < backups/your-backup.dump
```

The initialization SQL runs only on a new volume. Changing the password variables alone will not rotate an existing database password. Never delete the production volume to fix a login error. To rotate the API secret, generate a fresh value with `openssl rand -hex 32` in a private terminal. Replace it on the VPS and in Vercel Production, rerun `./deploy/vps.sh up` and redeploy Vercel. Expect a short interruption until both match. For a temporary demo, remove public routes and revoke the tunnel token after judging. Retain or delete demo data according to your privacy commitments.
