#!/usr/bin/env bash
# Run inside a private network namespace. Only the throwaway squashfs copy changes.
set -euo pipefail
fs=$1
qemu=$(command -v qemu-aarch64-static || command -v qemu-aarch64)
cp --remove-destination "$(command -v busybox)" "$fs/bin/sh"
cp "$qemu" "$fs/qemu"
mv "$fs/sbin/validate_data" "$fs/sbin/validate_data.arm"
printf '#!/bin/sh\nexec /qemu /sbin/validate_data.arm "$@"\n' > "$fs/sbin/validate_data"
chmod 755 "$fs/sbin/validate_data"
mkdir -p "$fs"/{var/run/ubus,var/run/homeproxy,tmp,dev}
touch "$fs/dev/null"
head -c 4096 /dev/urandom > "$fs/dev/urandom"
cp "$fs/dev/urandom" "$fs/dev/random"
sed -i "s/option main_node 'nil'/option main_node 'testnode'/" "$fs/etc/config/homeproxy"
cat >> "$fs/etc/config/homeproxy" <<'UCI'
config node 'testnode'
    option label 'test'
    option type 'socks'
    option address '192.0.2.1'
    option port '1080'
    option socks_version '5'
UCI
# Drop privileges before running any target programs.
# ubusd resolves its peers against the firmware's passwd database. A host
# runner UID (e.g. 1001) need not exist in the guest. Use its nobody account.
user=$(awk -F: '$1 == "nobody" {print $3 ":" $4}' "$fs/etc/passwd")
[[ "$user" =~ ^[1-9][0-9]*:[1-9][0-9]*$ ]]
owner=$(stat -c '%u:%g' "$fs")
cleanup() {
    if [[ -n "${pid:-}" ]]; then
        kill "$pid" 2>/dev/null || true
        wait "$pid" || true
    fi
    # TemporaryDirectory is removed by the original unprivileged CI user.
    chown -Rh "$owner" "$fs/tmp" "$fs/dev"
}
trap cleanup EXIT
chown -Rh "$user" "$fs/tmp" "$fs/dev"
chmod 755 "$fs" "$fs/etc/config"
chmod 644 "$fs/etc/config/homeproxy"
guest=(chroot --userspec="$user" "$fs" /qemu)
"${guest[@]}" /sbin/ubusd &
pid=$!
for i in {1..50}; do
    [ ! -S "$fs/var/run/ubus/ubus.sock" ] || break
    sleep .1
done
kill -0 "$pid"
timeout 10 "${guest[@]}" /usr/bin/ucode -e 'if (!require("ubus").connect()) die("HomeProxy test: ubus unavailable");'
for script in generate_client update_subscriptions generate_server; do
    timeout 30 "${guest[@]}" /usr/bin/ucode -S -c -o /tmp/test.ucb "/etc/homeproxy/scripts/$script.uc"
done
timeout 30 "${guest[@]}" /usr/bin/ucode -S /etc/homeproxy/scripts/generate_client.uc /tmp/sing-box-c.json
grep -Fq '192.0.2.1' "$fs/tmp/sing-box-c.json"
timeout 30 "${guest[@]}" /usr/bin/sing-box check -c /tmp/sing-box-c.json
echo 'HomeProxy candidate and sing-box check passed'
