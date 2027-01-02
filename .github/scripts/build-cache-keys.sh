#!/usr/bin/env bash
# Compute after defconfig. Only the toolchain cache may restore completion stamps.
set -euo pipefail
export LC_ALL=C
cd "$GITHUB_WORKSPACE/wrt"
test -s .config
scope="$WRT_TARGET-$WRT_INFO-$WRT_BRANCH"
digest="$({
    uname -sm
    cat /etc/os-release
    gcc -dumpfullversion
    ldd --version
    git ls-tree HEAD -- scripts
    tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -cf - -- \
        Makefile rules.mk Config.in config include tools toolchain \
        target/linux/generic "target/linux/$WRT_TARGET"
    # Package, image and modem choices must not split otherwise identical toolchains.
    grep -E '^CONFIG_(ARCH=|CPU_|TARGET_(ARCH|BOARD|SUBTARGET|SUFFIX|OPTIMIZATION)|LINUX_[0-9]|KERNEL_HEADERS|GCC|BINUTILS|LIBC|USE_(MUSL|GLIBC|UCLIBC|EXTERNAL_TOOLCHAIN)|MUSL|GLIBC|TOOLCHAIN|HOST_|OPTIMIZE_HOST_TOOLS|EXTRA_OPTIMIZATION|BUILD_SUFFIX|BPF_TOOLCHAIN|CCACHE|SOFT_FLOAT|HAS_FPU|USE_RUST_TOOLCHAIN|RUST_|SSP|FORTIFY|PKG_ASLR|DEBUG=)' .config | sort
} | sha256sum | cut -d' ' -f1)"
{
    echo "WRT_TOOLCHAIN_CACHE_KEY=wrt-tc-v2-$scope-$digest"
    echo "WRT_CCACHE_CACHE_KEY=ccache-v2-$scope-$WRT_HASH"
    # Keep the existing download key so a schema change doesn't duplicate multiple GB.
    echo "WRT_DOWNLOAD_CACHE_KEY=wrt-dl-$WRT_INFO-$WRT_BRANCH-$WRT_HASH"
} | tee -a "$GITHUB_ENV"
