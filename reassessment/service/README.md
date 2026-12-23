# AHRF research calculator

The service returns a 24-hour joint probability for a synthetic 12-predictor assessment. It implements the original four-class model. Do not enter patient data or use the result for treatment decisions.

## Local operation

Use Node.js 24. There are no package dependencies. Place the authorised model export outside this directory, readable only by the service account. The loader checks its SHA-256 digest. The browser has no upload control and cannot request the fitted trees from this application.

~~~sh
export AHRF_MODEL=/secure/AHRF_local.json
node check.cjs fixtures/cases.js
node server.cjs
~~~

In the repository checkout, use the existing fixture path `../cases.js` instead of `fixtures/cases.js`. Open http://127.0.0.1:8765/ on the host. Run Fill example, then Calculate probability. Expect 15.9%. Change the 24-hour balance to 400 mL and calculate again. Expect 14.8%. Clear the form before a new example.

The application accepts a 12-element array in the order used in the study fit. Use JSON null for unavailable measurements. The page converts creatinine from µmol/L to mg/dL. A changed form clears the previous result. The service sends one rounded percentage. The application does not write entered values to disk.

## Continuous deployment

Use an authorised always-on machine. Serve the application at the root of a dedicated HTTPS origin. Keep the private export, account credentials, environment and proxy secret outside source control, the document root and deployment archives.

1. Install the application under /opt/ahrf, install Node.js 24 and create an unprivileged ahrf service account. Validate the model using check.cjs before making it available. Use a protected /etc/ahrf directory and grant only the service account read access to its model.
2. Copy deploy/service.env.example to /etc/ahrf/service.env. Set AHRF_ORIGIN to the exact HTTPS origin with no path or trailing slash. Use a new secret from `openssl rand -hex 32` for AHRF_PROXY_KEY. Restrict the file to the administrator. Leave the port bound to loopback.
3. Review deploy/ahrf.service. Set the installed Node executable path and install the unit. Use `systemctl daemon-reload` and `systemctl enable --now ahrf.service` after provisioning the service account, directory and environment.
4. Configure the local reverse proxy from deploy/nginx.conf.example. Replace the hostname, certificate, key, authentication file and proxy secret. Provision separate research accounts with hashed passwords or an institutional identity gateway. The proxy must overwrite both identity headers. Keep the configuration secret. Confirm the proxy configuration with `nginx -t` before reloading. Disable request body logging, telemetry and caching at every layer.
5. Verify anonymous requests are denied. From a second device, sign in, reproduce both examples and confirm /AHRF_local.json is inaccessible. Confirm there is no direct external access to the Node port. Test expiry and revocation of researcher access. Monitor availability and request limits. The HTTPS service has no four-hour trial cutoff.

The service has a per-account rate limit. Access to model outputs can still disclose information about a fitted model. Follow all research data-use terms. The operator must approve hosting, access and retention. A proxy example is not a certificate of regulatory compliance or clinical validation.

## Optional temporary online demonstration

Use only where explicitly permitted. This trial uses the public EMQX test broker over WSS, port 8084. It connects outwards without opening an inbound port. The relay sees connection and traffic metadata. No patient data are allowed. The visitor and host use Web Crypto P-256, HKDF and AES-GCM. The invitation contains a secret. Anyone with the complete invitation can obtain results. Never put an invitation in a public file or send it to a group without permission.

Run `node invite.cjs` with AHRF_MODEL set as above. Keep the terminal open. Send the full printed link privately to the intended research collaborators. The browser uses the invitation fragment and connects to the study host. A bare link cannot calculate. Press Control+C to invalidate the session. The whole session is limited to four hours and 240 calculations. Sleep, firewalls, loss of connectivity, relay outages and incorrect device clocks can interrupt it. This temporary mode is independent of the permanent service described above.
