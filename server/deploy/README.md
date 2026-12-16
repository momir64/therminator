# Deployment

`therminator-checkup` restarts all DietPi services when the public URL answers `503`. It runs as root, so it is installed root-owned outside `/opt/therminator`. Do not run it from the app folder: the `therminator` user owns that folder and could rewrite the script to get root.

```bash
sudo install -m 755 -o root -g root server/deploy/therminator-checkup /usr/local/sbin/therminator-checkup
sudo cp server/deploy/therminator-checkup.service server/deploy/therminator-checkup.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now therminator-checkup.timer
```

Edit the URL inside the script for your own domain.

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
