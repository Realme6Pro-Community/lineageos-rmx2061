#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Install only on a fresh, dedicated Ubuntu 24.04 build machine.
set -eo pipefail
[[ $(uname -sm) == 'Linux x86_64' && $EUID != 0 ]] || exit 2
sudo apt-get -o DPkg::Lock::Timeout=300 update -q
sudo env DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=300 install -qy \
    bc bison build-essential ccache curl erofs-utils flex g++-multilib gcc-multilib git git-lfs \
    gnupg gperf imagemagick kmod protobuf-compiler python3-protobuf lib32readline-dev lib32z1-dev \
    libdw-dev libelf-dev libgnutls28-dev lz4 libsdl1.2-dev libssl-dev libxml2 libxml2-utils \
    lzop openjdk-21-jre-headless openssl pngcrush repo rsync schedtool squashfs-tools \
    util-linux xsltproc xxd zip unzip zlib1g-dev
echo 'Dependencies installed. Configure Git identity and Git LFS for your build account before repo init.'
