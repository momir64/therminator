# Deployment

`therminator-checkup` restarts all DietPi services when the public URL answers `503`. It runs as root, so it is installed root-owned outside `/opt/therminator`. Do not run it from the app folder: the `therminator` user owns that folder and could rewrite the script to get root.

```bash
sudo install -m 755 -o root -g root server/deploy/therminator-checkup /usr/local/sbin/therminator-checkup
sudo cp server/deploy/therminator-checkup.service server/deploy/therminator-checkup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now therminator-checkup.timer
```

Edit the URL inside the script for your own domain.

## Web app

The server serves the files in `server/web` to requests whose host is `clock.moma.rs`, so whatever forwards to port 200 has to keep the `Host` header. It also has to run on the same machine, as the server only listens on `127.0.0.1`. The files aren't committed: GitHub Actions builds `app/webApp` on every push that changes `app/`, and `update-therminator` downloads that build. With the repository cloned to `/opt/therminator`:

```bash
sudo install -m 755 -o root -g root server/deploy/update-therminator /usr/local/sbin/update-therminator
sudo update-therminator
```

Edit `PAGE_HOST` in `main.py` and the download address in `update-therminator` for your own domain and repository.

## Sandbox

The `*.service.d/hardening.conf` drop-ins restrict `therminator`, `therminator-camera` and `therminator-display`. The services must already exist and run as the `therminator` user.

```bash
for unit in therminator therminator-camera therminator-display; do
  sudo mkdir -p /etc/systemd/system/$unit.service.d
  sudo cp server/deploy/$unit.service.d/hardening.conf /etc/systemd/system/$unit.service.d/
done
sudo systemctl daemon-reload
sudo systemctl restart therminator-camera therminator therminator-display
```

The server and camera share a socket in `/tmp`, so they do not get a private `/tmp`. The display service needs `/home/therminator` for X, and keeps realtime scheduling.
