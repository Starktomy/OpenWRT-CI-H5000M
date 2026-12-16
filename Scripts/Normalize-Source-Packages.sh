#!/bin/bash
# Old SDK branches still ship proto-bonding; current mainline feeds do not.
set -euo pipefail
if ! grep -rqs --include=Makefile -E '^define Package/proto-bonding([[:space:]]|$)' ./package/ ./feeds/; then
    sed -i '/^CONFIG_PACKAGE_proto-bonding=/d' .config
    echo 'proto-bonding: source does not provide the legacy package; keeping kmod-bonding'
fi
