#!/bin/bash
# macOS build variant of build.sh (xPack riscv-none-elf-gcc, Apple Silicon)
set -e

PROJECT_ROOT="$(cd "$(dirname "$0")" && pwd)"
TOOLCHAIN="/tmp/tc/xpack-riscv-none-elf-gcc-15.2.0-1"
CC="${TOOLCHAIN}/bin/riscv-none-elf-gcc"
OBJCOPY="${TOOLCHAIN}/bin/riscv-none-elf-objcopy"
SIZE="${TOOLCHAIN}/bin/riscv-none-elf-size"

BUILD_DIR="${PROJECT_ROOT}/build"
mkdir -p "${BUILD_DIR}"

ARCH_FLAGS="-march=rv32imac_zicsr -mabi=ilp32"
OPT_FLAGS="-Os -g -fmessage-length=0 -fsigned-char -ffunction-sections -fdata-sections -fno-common"
CFLAGS="${ARCH_FLAGS} ${OPT_FLAGS} -Wall"

INCLUDES="-I${PROJECT_ROOT}/StdPeriphDriver/inc -I${PROJECT_ROOT}/RVMSIS -I${PROJECT_ROOT}/Lib -I${PROJECT_ROOT}"

LINK_LIBS="-L${PROJECT_ROOT}/StdPeriphDriver -L${PROJECT_ROOT} -lISP583"
LINKFLAGS="-T${PROJECT_ROOT}/Ld/Link.ld -nostartfiles --specs=nano.specs --specs=nosys.specs -Wl,--gc-sections -Wl,--print-memory-usage"

SOURCES=(
  "src/Main.c"
  "Lib/ws2812b.c"
  "StdPeriphDriver/CH58x_adc.c"
  "StdPeriphDriver/CH58x_clk.c"
  "StdPeriphDriver/CH58x_flash.c"
  "StdPeriphDriver/CH58x_gpio.c"
  "StdPeriphDriver/CH58x_i2c.c"
  "StdPeriphDriver/CH58x_pwm.c"
  "StdPeriphDriver/CH58x_pwr.c"
  "StdPeriphDriver/CH58x_spi0.c"
  "StdPeriphDriver/CH58x_spi1.c"
  "StdPeriphDriver/CH58x_sys.c"
  "StdPeriphDriver/CH58x_timer0.c"
  "StdPeriphDriver/CH58x_timer1.c"
  "StdPeriphDriver/CH58x_timer2.c"
  "StdPeriphDriver/CH58x_timer3.c"
  "StdPeriphDriver/CH58x_uart0.c"
  "StdPeriphDriver/CH58x_uart1.c"
  "StdPeriphDriver/CH58x_uart2.c"
  "StdPeriphDriver/CH58x_uart3.c"
  "StdPeriphDriver/CH58x_usb2dev.c"
  "StdPeriphDriver/CH58x_usb2hostBase.c"
  "StdPeriphDriver/CH58x_usb2hostClass.c"
  "StdPeriphDriver/CH58x_usbdev.c"
  "StdPeriphDriver/CH58x_usbhostBase.c"
  "StdPeriphDriver/CH58x_usbhostClass.c"
  "RVMSIS/core_riscv.c"
)

OBJECTS=""
for src in "${SOURCES[@]}"; do
  rel="${src##*/}"
  obj="${BUILD_DIR}/${rel%.c}.o"
  "${CC}" -c ${CFLAGS} ${INCLUDES} "${PROJECT_ROOT}/${src}" -o "${obj}"
  OBJECTS="${OBJECTS} ${obj}"
done

echo "--- Assembling startup ---"
"${CC}" -c ${CFLAGS} ${INCLUDES} "${PROJECT_ROOT}/Startup/startup_CH583.S" -o "${BUILD_DIR}/startup_CH583.o"
OBJECTS="${OBJECTS} ${BUILD_DIR}/startup_CH583.o"

echo "--- Linking ---"
"${CC}" ${ARCH_FLAGS} ${OBJECTS} ${LINKFLAGS} ${LINK_LIBS} -o "${BUILD_DIR}/KVM-Card-Mini.elf"

echo "--- Generating outputs ---"
"${OBJCOPY}" -O ihex "${BUILD_DIR}/KVM-Card-Mini.elf" "${BUILD_DIR}/KVM-Card-Mini.hex"
"${OBJCOPY}" -O binary "${BUILD_DIR}/KVM-Card-Mini.elf" "${BUILD_DIR}/KVM-Card-Mini.bin"
"${SIZE}" "${BUILD_DIR}/KVM-Card-Mini.elf"
echo "=== Build complete ==="
