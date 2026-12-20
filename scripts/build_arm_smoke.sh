#!/usr/bin/env bash
set -eo pipefail

SDK_ENV=/opt/fsl-imx-wayland/4.9.88-2.0.0/environment-setup-cortexa9hf-neon-poky-linux-gnueabi
FACE_PROJECT_DIR=${FACE_PROJECT_DIR:-/home/uptech/faceproj}
NCNN_PREFIX=${NCNN_PREFIX:-/home/uptech/ncnn-arm-install}
BUILD_DIR=${BUILD_DIR:-${FACE_PROJECT_DIR}/build-arm}

if [[ ! -r "${SDK_ENV}" ]]; then
    printf 'SDK environment not found: %s\n' "${SDK_ENV}" >&2
    exit 1
fi
if [[ ! -f "${NCNN_PREFIX}/lib/cmake/ncnn/ncnnConfig.cmake" ]]; then
    printf 'ncnn CMake package not found under: %s\n' "${NCNN_PREFIX}" >&2
    exit 1
fi

# The vendor SDK script references LD_LIBRARY_PATH before initializing it.
# Keep nounset disabled while loading that script, then restore strict mode.
set +u
source "${SDK_ENV}"
set -u
mkdir -p "${BUILD_DIR}"
cd "${BUILD_DIR}"
cmake "${FACE_PROJECT_DIR}" \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_MAKE_PROGRAM=/usr/bin/make \
    -Dncnn_DIR="${NCNN_PREFIX}/lib/cmake/ncnn" \
    -DCMAKE_PREFIX_PATH="${OECORE_TARGET_SYSROOT}/usr;${NCNN_PREFIX}"
cmake --build . -- -j2
file "${BUILD_DIR}/face_model_smoke"
