# Deploying Husika Alert to husika.rowset.co

Same shape as the other RowSet apps: gunicorn as a systemd service on
127.0.0.1:8020, then a reverse proxy for the subdomain with TLS.
Runs fine with no API key (deterministic template path); add a key later to turn
on the live LLM polish.

The RowSet droplet serves every subdomain through **Caddy** (auto-TLS), which is
what husika.rowset.co actually runs on, so use Option A in step 6. Option B is
the generic nginx + certbot path for a droplet without Caddy.

## 0. DNS (do this first so the cert can validate)

Add an A record:  `husika.rowset.co`  ->  <droplet public IP>
Wait for it to resolve:  `dig +short husika.rowset.co`

## 1. Get the code onto the droplet

```bash
sudo git clone https://github.com/mark124/husika-alert /opt/husika-alert
cd /opt/husika-alert
```

(Later updates:  `cd /opt/husika-alert && sudo git pull`)

## 2. Virtualenv + dependencies

```bash
sudo python3 -m venv /opt/husika-alert/.venv
sudo /opt/husika-alert/.venv/bin/pip install -U pip
sudo /opt/husika-alert/.venv/bin/pip install -r requirements.txt gunicorn
```

Sanity check the entrypoint before wiring up the service:

```bash
sudo /opt/husika-alert/.venv/bin/gunicorn --workers 1 --bind 127.0.0.1:8020 wsgi:app &
sleep 2 && curl -s localhost:8020/ | head -n 3 && curl -s "localhost:8020/api/situation?district=KE-NYA" | head -c 200
kill %1
```

## 3. (Optional) live LLM polish

Only if you want Claude to naturalise the messages live. Without this file the
app serves the grounded templates.

```bash
echo 'ANTHROPIC_API_KEY=sk-ant-REPLACE_ME' | sudo tee /etc/husika-alert.env
sudo chmod 600 /etc/husika-alert.env
```

## 4. Ownership

```bash
sudo chown -R www-data:www-data /opt/husika-alert
```

## 5. systemd service

```bash
sudo cp /opt/husika-alert/deploy/husika.service /etc/systemd/system/husika.service
sudo systemctl daemon-reload
sudo systemctl enable --now husika
systemctl status husika --no-pager
curl -s localhost:8020/ | head -n 3      # should be the app HTML
```

## 6. Reverse proxy + TLS

Pick the option that matches the box.

### Option A: Caddy (what husika.rowset.co runs on)

Caddy already owns :80/:443 and provisions + renews TLS automatically via its own
ACME, so there is no certbot step. Back up, append the site block, validate BEFORE
reloading (a bad config is rejected and the running config is kept), then reload:

```bash
sudo cp /etc/caddy/Caddyfile /etc/caddy/Caddyfile.bak-husika
cat /opt/husika-alert/deploy/husika.caddy | sudo tee -a /etc/caddy/Caddyfile >/dev/null
sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
sudo systemctl reload caddy
```

The cert is issued on the first HTTPS request; give it a few seconds.

### Option B: nginx + certbot (generic droplet)

```bash
sudo cp /opt/husika-alert/deploy/nginx-husika.conf /etc/nginx/sites-available/husika.rowset.co
sudo ln -s /etc/nginx/sites-available/husika.rowset.co /etc/nginx/sites-enabled/husika.rowset.co
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d husika.rowset.co
```

## 7. Verify

- Open https://husika.rowset.co
- Switch the district to Nyandarua County, confirm the flood scenario loads.
- `sudo journalctl -u husika -f` to watch requests / errors.

## Notes

- Port 8020 is arbitrary. If another app already uses it, change it in
  `deploy/husika.service` and in whichever proxy config you used
  (`deploy/husika.caddy` or `deploy/nginx-husika.conf`), then restart husika and
  reload the proxy.
- Update in place later: `cd /opt/husika-alert && sudo git pull && sudo systemctl restart husika`.
- One gunicorn worker is deliberate: approve / edit / reject state is in-memory
  per process. Do not raise `--workers`; use `--threads` if you need concurrency.
- Broadcast is simulated; no SMS/WhatsApp gateway or outbound credentials exist.
