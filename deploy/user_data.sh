#!/bin/bash
# First-boot script for the EC2 instance (Amazon Linux 2023). The line with SITE_HOST_VALUE is
# filled in when the instance is launched.
set -euxo pipefail
dnf install -y docker git
systemctl enable --now docker
# 2 GB of swap, so an image build cannot run a small instance out of memory.
if [ ! -f /swapfile ]; then
  dd if=/dev/zero of=/swapfile bs=1M count=2048 status=none
  chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi
git clone https://github.com/swapnil18800/fde-academy-hackathon-ragnarok.git /srv/app
echo "SITE_HOST_VALUE" > /srv/site_host
cd /srv/app && bash deploy/remote_deploy.sh || true
